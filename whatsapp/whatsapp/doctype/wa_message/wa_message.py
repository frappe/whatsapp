# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import json

import frappe
import requests
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from whatsapp.whatsapp.api.utils import (
	MEDIA_HEADER_TYPES,
	build_interactive_buttons_payload,
	build_interactive_list_payload,
	build_media_message_payload,
	build_reaction_message_payload,
	build_template_message_payload,
	build_text_message_payload,
	get_header_media_file,
	get_managed_doctypes,
	log,
)
from whatsapp.whatsapp.api.whatsapp import WhatsApp
from whatsapp.whatsapp.doctype.wa_profile.wa_profile import lock_profile
from whatsapp.whatsapp.flows.response_actions import run_response_actions
from whatsapp.whatsapp.flows.send import (
	assign_flow_token,
	flow_button_components,
	interactive_flow_payload,
	validate_flow_inputs_reference,
	validate_sendable_flows,
	validate_update_reference_permission,
)

# Meta keeps uploaded media for 30 days.
SEND_MEDIA_ID_TTL = 25 * 24 * 60 * 60


class WAMessage(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		amended_from: DF.Link | None
		context_message_id: DF.Data | None
		conversation_id: DF.Data | None
		direction: DF.Literal["Outgoing", "Incoming"]
		error_code: DF.Data | None
		error_message: DF.LongText | None
		flow: DF.Link | None
		flow_action_data: DF.JSON | None
		flow_button_index: DF.Int
		flow_cta: DF.Data | None
		flow_mode: DF.Literal["Published", "Draft"]
		flow_response: DF.JSON | None
		flow_screen: DF.Data | None
		flow_sensitive_keys: DF.JSON | None
		flow_template: DF.Link | None
		flow_token: DF.Data | None
		is_template: DF.Check
		media_id: DF.Data | None
		media_url: DF.Data | None
		message: DF.LongText | None
		message_id: DF.Data | None
		mime_type: DF.Data | None
		reference_docname: DF.DynamicLink | None
		reference_doctype: DF.Link | None
		status: DF.Literal["Pending", "Sent", "Delivered", "Read", "Failed"]
		template_body_parameters: DF.Code | None
		template_header_parameters: DF.Code | None
		timestamp: DF.Datetime | None
		to: DF.Link
		whatsapp_account: DF.Link
		whatsapp_template: DF.Link | None
	# end: auto-generated types

	def before_insert(self) -> None:
		if self.direction == "Outgoing" and not self.whatsapp_account:
			default_account = frappe.db.get_single_value("WA Settings", "default_account")
			if default_account:
				self.whatsapp_account = default_account

	def after_insert(self) -> None:
		self.notify_change()

	def validate(self) -> None:
		if self.direction == "Outgoing":
			self._validate_outgoing()
			self._set_from_number()
			self._resolve_reply_to_context()
			self._validate_interactive()
			assign_flow_token(self)
			if self.is_template and self.reference_docname:
				self._populate_template_parameters()

	def before_submit(self) -> None:
		if self.direction == "Outgoing":
			self._send()

	def on_submit(self) -> None:
		if self.direction == "Outgoing" and self.status == "Sent":
			process_append_actions(self, trigger_on="Outgoing")
			self.run_notifications("on_send")
		elif self.direction == "Incoming" and self.flow_response:
			# Frappe runs Notifications, Webhooks and Server Scripts after this, so they see the actions' writes.
			run_response_actions(self)
			self.run_notifications("on_flow_response")

	def on_trash(self) -> None:
		frappe.db.delete(
			"WA Log",
			{"reference_doctype": "WA Message", "reference_docname": self.name},
		)
		self.notify_change()

	def notify_change(self) -> None:
		"""Tell any host rendering the reference document to refetch its messages.

		Scoped to that document's room, as `Communication.notify_change` is: joining one
		needs read permission, while the no-doctype fallback is the site room every Desk
		user is in — hence also the early return. `after_commit` keeps a client from
		refetching rows the transaction has not written yet, and paths that write with
		`frappe.db.set_value` skip controller hooks and must call this themselves.
		"""
		if not (self.reference_doctype and self.reference_docname):
			return

		frappe.publish_realtime(
			"whatsapp_message",
			{
				"reference_doctype": self.reference_doctype,
				"reference_docname": self.reference_docname,
			},
			doctype=self.reference_doctype,
			docname=self.reference_docname,
			after_commit=True,
		)

	def _validate_outgoing(self) -> None:
		if not self.to:
			frappe.throw(_("Recipient is required"))
		if not self.whatsapp_account:
			frappe.throw(_("WhatsApp Account is required"))
		if frappe.get_cached_value("WA Account", self.whatsapp_account, "disabled"):
			frappe.throw(_("This WhatsApp account is disabled"))
		self._check_profile_blocked()
		if self.is_template and self.whatsapp_template:
			self._validate_template_reference()

	def _check_profile_blocked(self) -> None:
		profile = frappe.get_cached_doc("WA Profile", self.to)
		if profile.status == "Blocked":
			frappe.throw(_("Cannot send message to blocked profile: {0}").format(profile.profile_name))

	def _set_from_number(self) -> None:
		if not self.get("from") and self.whatsapp_account:
			account = frappe.get_cached_doc("WA Account", self.whatsapp_account)
			self.set("from", account.phone_id)

	def _validate_interactive(self) -> None:
		buttons = self.get("interactive_buttons") or []
		list_items = self.get("interactive_list_items") or []
		if buttons and list_items:
			frappe.throw(_("Cannot have both interactive buttons and list items"))
		if len(buttons) > 3:
			frappe.throw(_("Maximum 3 interactive buttons allowed"))
		if len(list_items) > 10:
			frappe.throw(_("Maximum 10 list items allowed"))

	def _resolve_reply_to_context(self) -> None:
		if self.reply_to_message:
			replied = frappe.get_doc("WA Message", self.reply_to_message)
			self.context_message_id = replied.message_id

	def _validate_template_reference(self) -> None:
		template = frappe.get_cached_doc("WA Template", self.whatsapp_template)
		if template.template_variables:
			if not self.reference_docname:
				frappe.throw(_("Reference Document is required when template has variables"))
		validate_flow_inputs_reference(self, template)
		validate_update_reference_permission(self, template)

	def _populate_template_parameters(self) -> None:
		template = frappe.get_cached_doc("WA Template", self.whatsapp_template)
		if not template.reference_doctype:
			return

		ref_doc = frappe.get_doc(template.reference_doctype, self.reference_docname)

		body_params = {}
		header_params = {}

		for var in template.template_variables:
			if not var.variable_field:
				continue
			value = ref_doc.get(var.variable_field)
			check_str = f"{{{{{var.variable_name}}}}}"
			is_header = (
				template.header_type == "Text" and template.header_text and check_str in template.header_text
			)
			if is_header:
				header_params[var.variable_name] = str(value or "")
			else:
				body_params[var.variable_name] = str(value or "")

		self.template_body_parameters = json.dumps(body_params)
		if header_params:
			self.template_header_parameters = json.dumps(next(iter(header_params.values())))

	def _get_mime_type(self, file_name: str) -> str:
		ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
		mime_map = {
			"jpg": "image/jpeg",
			"jpeg": "image/jpeg",
			"png": "image/png",
			"gif": "image/gif",
			"webp": "image/webp",
			"mp4": "video/mp4",
			"3gp": "video/3gp",
			"mp3": "audio/mpeg",
			"ogg": "audio/ogg",
			"pdf": "application/pdf",
			"doc": "application/msword",
			"docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
		}
		return mime_map.get(ext, "application/octet-stream")

	def _send(self) -> None:
		validate_sendable_flows(self)
		account = frappe.get_doc("WA Account", self.whatsapp_account)
		settings = frappe.get_single("WA Settings")
		client = _get_whatsapp_client(account, settings)

		if self.attach and not self.is_template:
			self._upload_attachment(client)

		if self.is_template and self.whatsapp_template and not self.template_header_parameters:
			self._upload_template_header(client)

		payload = self._build_payload()
		try:
			log(
				"Info",
				"Message",
				f"Sending {self.direction} message to {self.to}",
				account=self.whatsapp_account,
				reference_doctype="WA Message",
				reference_docname=self.name,
				request_data=payload,
			)
			result = client.send_message(payload)
			messages = result.get("messages", [])
			self.message_id = self.message_id or (messages[0].get("id") if messages else None)
			self.timestamp = now_datetime()
			self.status = "Sent"
			log(
				"Info",
				"Message",
				f"Message sent successfully to {self.to}, id={self.message_id}",
				account=self.whatsapp_account,
				reference_doctype="WA Message",
				reference_docname=self.name,
				response_data=result,
			)
		except requests.HTTPError as e:
			self.status = "Failed"
			self.error_message = str(e)
			log(
				"Error",
				"Message",
				f"Message send failed to {self.to}: {e}",
				account=self.whatsapp_account,
				reference_doctype="WA Message",
				reference_docname=self.name,
				request_data=payload,
				response_data=getattr(e, "response", None) and e.response.text,
				traceback=frappe.get_traceback(),
			)
			frappe.logger("whatsapp").error("Message send failed", exc_info=True)
			self.db_set("status", "Failed")
			self.db_set("error_message", str(e))
			self.run_notifications("on_send_failed")
			frappe.throw(_("Failed to send message: {0}").format(str(e)))

	def _upload_attachment(self, client: WhatsApp) -> None:
		file_doc = frappe.get_doc("File", self.attach)
		self.mime_type = getattr(file_doc, "content_type", None) or self._get_mime_type(file_doc.file_name)
		try:
			self.media_id = client.upload_media(
				file_doc.get_content(), self.mime_type, file_doc.file_name
			).get("id")
		except requests.HTTPError as e:
			self._fail_send(str(e), f"Media upload failed for {self.to}: {e}")
			frappe.throw(_("Failed to upload media: {0}").format(str(e)))

	def _upload_template_header(self, client: WhatsApp) -> None:
		template_doc = frappe.get_doc("WA Template", self.whatsapp_template)
		if template_doc.header_type not in MEDIA_HEADER_TYPES or not template_doc.header_media:
			return

		file_doc = get_header_media_file(template_doc.header_media)
		if not file_doc:
			self._fail_missing_header_file(template_doc.header_media)

		self.mime_type = getattr(file_doc, "content_type", None) or self._get_mime_type(file_doc.file_name)
		cache_key = f"wa_template_header_media:{self.whatsapp_account}:{file_doc.name}"
		self.media_id = frappe.cache.get_value(cache_key)
		if self.media_id:
			return

		try:
			content = file_doc.get_content()
		except OSError:
			self._fail_missing_header_file(template_doc.header_media)

		try:
			self.media_id = client.upload_media(content, self.mime_type, file_doc.file_name).get("id")
		except requests.HTTPError as e:
			self._fail_send(str(e), f"Template header media upload failed for {self.to}: {e}")
			frappe.throw(_("Failed to upload template header media: {0}").format(str(e)))
		frappe.cache.set_value(cache_key, self.media_id, expires_in_sec=SEND_MEDIA_ID_TTL)

	def _fail_missing_header_file(self, header_media: str) -> None:
		error = _("The template sample file {0} is missing.").format(header_media)
		self._fail_send(error, f"Template header file {header_media} missing for {self.to}")
		frappe.throw(error)

	def _fail_send(self, error: str, log_message: str) -> None:
		self.status = "Failed"
		self.error_message = error
		log(
			"Error",
			"Message",
			log_message,
			account=self.whatsapp_account,
			reference_doctype="WA Message",
			reference_docname=self.name,
			traceback=frappe.get_traceback(),
		)
		self.db_set("status", "Failed")
		self.db_set("error_message", error)
		self.run_notifications("on_send_failed")

	def _build_payload(self) -> dict:
		profile = frappe.get_cached_doc("WA Profile", self.to)
		to_phone = profile.phone_number

		buttons = self.get("interactive_buttons") or []
		list_items = self.get("interactive_list_items") or []

		if self.reaction is not None and self.context_message_id and not self.is_template:
			return build_reaction_message_payload(
				to=to_phone,
				message_id=self.context_message_id,
				emoji=self.reaction or None,
			)

		if self.flow and not self.is_template:
			return interactive_flow_payload(self, to_phone)

		if buttons and not self.is_template:
			return build_interactive_buttons_payload(
				to=to_phone,
				body_text=self.message or "",
				buttons=[{"title": b.title, "id": b.button_id} for b in buttons],
			)
		if list_items and not self.is_template:
			return build_interactive_list_payload(
				to=to_phone,
				body_text=self.message or "",
				items=[
					{"title": i.title, "description": i.description, "id": i.list_item_id} for i in list_items
				],
			)

		if self.attach and not self.is_template and self.media_id:
			return build_media_message_payload(
				to=to_phone,
				media_id=self.media_id,
				mime_type=self.mime_type,
				caption=self.message or None,
				file_name=frappe.db.get_value("File", self.attach, "file_name"),
			)

		if self.is_template:
			template_doc = frappe.get_cached_doc("WA Template", self.whatsapp_template)
			body_params = json.loads(self.template_body_parameters or "{}")

			header_params = self.template_header_parameters
			if template_doc.header_type in MEDIA_HEADER_TYPES and self.media_id and not header_params:
				header_params = json.dumps({"id": self.media_id})

			payload = build_template_message_payload(
				to=to_phone,
				template_doc=template_doc,
				body_parameters=body_params,
				header_parameters=header_params,
				button_components=flow_button_components(self, template_doc),
			)
		else:
			payload = build_text_message_payload(to=to_phone, text=self.message or "")

		if self.context_message_id:
			payload["context"] = {"message_id": self.context_message_id}

		return payload


def process_append_actions(doc, trigger_on: str) -> None:
	"""Attach the message to a document. A reference the message already carries is kept,
	else the conversation's latest one to an append action's target is reused, and only a
	conversation with none creates documents from the account's append actions. Rows for a
	host's managed doctypes are left to that host."""
	if doc.reference_doctype and doc.reference_docname:
		return

	account = frappe.get_cached_doc("WA Account", doc.whatsapp_account)
	managed = get_managed_doctypes()
	actions = [
		action
		for action in account.get("append_actions", [])
		if action.trigger_on in (trigger_on, "Both") and action.append_to and action.append_to not in managed
	]
	if not actions:
		return

	lock_profile(doc.to)
	targets = [action.append_to for action in actions]
	reference = _previous_reference(doc, targets) or _create_from_actions(doc, actions)
	if not reference:
		return

	doctype, docname = reference
	doc.db_set({"reference_doctype": doctype, "reference_docname": docname})
	_link_profile(doc.to, doctype, docname)
	doc.notify_change()


def _previous_reference(doc, targets: list[str]) -> tuple[str, str] | None:
	# for_update reads rows committed after this transaction's snapshot began, which a
	# plain read under REPEATABLE READ would miss.
	row = frappe.db.get_value(
		"WA Message",
		{
			"to": doc.to,
			"name": ("!=", doc.name),
			"reference_doctype": ("in", targets),
			"reference_docname": ("is", "set"),
		},
		["reference_doctype", "reference_docname"],
		order_by="creation desc",
		for_update=True,
	)
	return tuple(row) if row else None


def _create_from_actions(doc, actions) -> tuple[str, str] | None:
	profile = frappe.get_cached_doc("WA Profile", doc.to)
	reference = None

	for action in actions:
		try:
			new_doc = frappe.new_doc(action.append_to)

			# a mapped field is written even when the message carries no value, so an
			# empty field on the created document means exactly that
			if action.sender_field:
				new_doc.set(action.sender_field, profile.phone_number)

			if action.sender_name_field:
				new_doc.set(action.sender_name_field, profile.profile_name)

			if action.message_field:
				new_doc.set(action.message_field, doc.message)

			if action.timestamp_field:
				new_doc.set(action.timestamp_field, doc.timestamp)

			new_doc.insert(ignore_permissions=True)

			reference = reference or (action.append_to, new_doc.name)
		except Exception:
			log(
				"Error",
				"Message",
				f"Append action failed: could not create {action.append_to} from message",
				account=doc.whatsapp_account,
				reference_doctype="WA Message",
				reference_docname=doc.name,
				traceback=frappe.get_traceback(),
			)
			frappe.log_error(
				title="WhatsApp Append Action Failed",
				message=f"Failed to create {action.append_to} from message {doc.name}: {frappe.get_traceback()}",
			)

	return reference


def _link_profile(profile_name: str, doctype: str, docname: str) -> None:
	profile = frappe.get_doc("WA Profile", profile_name)
	if any(link.link_doctype == doctype and link.link_name == docname for link in profile.links):
		return
	profile.append("links", {"link_doctype": doctype, "link_name": docname, "link_title": docname})
	profile.save(ignore_permissions=True)


def _get_whatsapp_client(account, settings) -> WhatsApp:
	return WhatsApp(
		args=frappe._dict(
			business_id=account.get("business_id"),
			app_id=account.get("app_id") or "",
			access_token=account.get_password("access_token"),
			phone_number_id=account.get("phone_id"),
			base_url=settings.get("whatsapp_api_url"),
			api_version=settings.get("whatsapp_api_version"),
			account_name=account.get("name"),
		)
	)
