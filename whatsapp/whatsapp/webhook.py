# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import datetime
import hashlib
import hmac
import json

import frappe
from frappe import _
from frappe.core.doctype.server_script.server_script_utils import (
	run_server_script_for_doc_event,
)
from frappe.utils.password import get_decrypted_password
from werkzeug.wrappers import Response

from whatsapp.whatsapp.api.utils import log, normalize_template_status
from whatsapp.whatsapp.doctype.wa_message.wa_message import (
	_get_whatsapp_client,
	process_append_actions,
)
from whatsapp.whatsapp.doctype.wa_profile.wa_profile import (
	get_or_create_profile,
	lock_profile,
)
from whatsapp.whatsapp.flows.receive import flow_response_fields
from whatsapp.whatsapp.flows.webhook import handle_flow_event

MESSAGE_FIELDS = frozenset({"messages", "message_template_status_update"})
CENTRAL_SIGNATURE_HEADER = "X-Frappe-Central-Signature"


class WABANotHere(frappe.ValidationError):
	# Central deletes its route for this WABA and site when the site answers 410
	http_status_code = 410


@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])
def handler():
	"""Dispatch Meta webhook requests: GET verifies, POST delivers events."""
	if frappe.request.method == "GET":
		return _verify()
	return _receive()


def _verify() -> Response:
	"""Verify webhook with Meta challenge-response.

	Meta requires the raw hub.challenge string as the response body. Returning
	a werkzeug Response bypasses Frappe's default as_json() builder, which
	would otherwise emit {"message": "<challenge>"} with Content-Type
	application/json and fail Meta's exact-match check.
	"""
	mode = frappe.form_dict.get("hub.mode")
	token = frappe.form_dict.get("hub.verify_token")
	challenge = frappe.form_dict.get("hub.challenge")

	if mode != "subscribe" or not token or not challenge:
		return Response("invalid request", status=403, mimetype="text/plain")

	settings = frappe.get_single("WA Settings")
	if token != (settings.get("webhook_verify_token") or ""):
		return Response("token mismatch", status=403, mimetype="text/plain")

	log("Info", "Webhook", "Webhook verified successfully")
	return Response(challenge, status=200, mimetype="text/plain")


def _receive() -> str:
	"""Receive incoming webhook events from Meta. Always 200 + Content-Type: text/plain."""
	payload = frappe.local.form_dict

	if frappe.get_request_header(CENTRAL_SIGNATURE_HEADER):
		_verify_central_signature(payload)
	elif _names_meta_connected_account(payload):
		# These accounts get their webhooks only through Central, signed per account.
		log("Error", "Webhook", "Unsigned webhook for an account connected with Meta")
		frappe.throw(_("Invalid signature"), frappe.PermissionError)
	elif secret := frappe.get_single("WA Settings").get("webhook_secret"):
		try:
			_verify_signature(secret)
		except Exception:
			log("Error", "Webhook", "HMAC signature verification failed", request_data=payload)
			raise

	log("Info", "Webhook", "Webhook payload received", request_data=payload)

	for entry in payload.get("entry", []):
		for change in entry.get("changes", []):
			field = change.get("field")
			value = change.get("value", {})

			if field == "messages":
				_handle_messages(value)
			elif field == "message_template_status_update":
				_handle_template_status(value)
			elif field == "flows" and secret:
				handle_flow_event(entry.get("id"), value)
			elif field == "flows":
				# Unsigned, anyone could change a Flow's status; the daily Flow sync keeps it current.
				log(
					"Warning",
					"Flow",
					"Ignored a Flow webhook event: Flow events need the Webhook Secret in WA Settings",
					response_data=value,
				)

	frappe.response.http_status_code = 200
	frappe.response["content_type"] = "text/plain"
	return "ok"


def _verify_signature(secret: str) -> None:
	raw = frappe.local.request.get_data(as_text=True)
	expected = frappe.get_request_header("X-Hub-Signature-256", "")
	if not expected.startswith("sha256="):
		frappe.throw(_("Invalid signature header"), frappe.AuthenticationError)

	digest = hmac.new(secret.encode(), raw.encode(), hashlib.sha256).hexdigest()
	if not hmac.compare_digest(f"sha256={digest}", expected):
		frappe.throw(_("HMAC signature mismatch"), frappe.AuthenticationError)


def _verify_central_signature(payload: dict) -> None:
	"""Check a webhook that Central relays for an account connected with Meta.

	Central signs the body with the webhook secret of the WABA in entry[].id.
	"""
	signature = frappe.get_request_header(CENTRAL_SIGNATURE_HEADER, "").removeprefix("sha256=")
	raw = frappe.local.request.get_data()
	waba_ids = {entry.get("id") for entry in payload.get("entry") or [] if isinstance(entry, dict)}
	if len(waba_ids) == 1 and (waba_id := waba_ids.pop()):
		accounts = frappe.get_all("WA Account", {"business_id": waba_id}, pluck="name")
		if not accounts:
			frappe.throw(_("No WhatsApp account here uses this WhatsApp Business Account"), WABANotHere)
		for account in accounts:
			secret = get_decrypted_password("WA Account", account, "webhook_secret", raise_exception=False)
			if not secret:
				continue
			digest = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
			if hmac.compare_digest(digest, signature):
				return

	log("Error", "Webhook", "Central signature verification failed")
	frappe.throw(_("Invalid signature"), frappe.PermissionError)


def _names_meta_connected_account(payload: dict) -> bool:
	"""True when the payload would reach or change a record of an account connected with Meta.

	Find each account the same way processing does: the WABA id in entry[].id, the
	account of each messages change (_account_for_phone), and the account of each
	message and template that a status update changes.
	"""
	accounts, message_ids, template_ids = set(), set(), set()
	for entry in payload.get("entry") or []:
		if not isinstance(entry, dict):
			continue
		if entry.get("id"):
			accounts.update(frappe.get_all("WA Account", {"business_id": entry["id"]}, pluck="name"))
		for change in entry.get("changes") or []:
			if not isinstance(change, dict) or not isinstance(value := change.get("value"), dict):
				continue
			if change.get("field") == "messages":
				accounts.add(_account_for_phone((value.get("metadata") or {}).get("phone_number_id")))
				message_ids.update(
					status.get("id") for status in value.get("statuses") or [] if isinstance(status, dict)
				)
			elif change.get("field") == "message_template_status_update":
				template_ids.add(value.get("message_template_id"))

	if message_ids := message_ids - {None, ""}:
		accounts.update(
			frappe.get_all("WA Message", {"message_id": ("in", list(message_ids))}, pluck="whatsapp_account")
		)
	if template_ids := template_ids - {None, ""}:
		accounts.update(
			frappe.get_all(
				"WA Template", {"whatsapp_template_id": ("in", list(template_ids))}, pluck="whatsapp_account"
			)
		)
	accounts -= {None, ""}
	return bool(
		accounts
		and frappe.db.exists("WA Account", {"name": ("in", list(accounts)), "connected_with_meta": 1})
	)


def _account_for_phone(phone_number_id: str | None) -> str | None:
	"""The account that a messages change goes to: matched by phone_id, else the default account."""
	return frappe.db.get_value("WA Account", {"phone_id": phone_number_id}, "name") or (
		frappe.db.get_single_value("WA Settings", "default_account") or None
	)


def _handle_messages(value: dict) -> None:
	metadata = value.get("metadata", {})
	phone_number_id = metadata.get("phone_number_id")

	account_name = _account_for_phone(phone_number_id)
	if not account_name:
		msg = f"No account found for phone_number_id={phone_number_id} and no default account set"
		log("Error", "Webhook", msg, response_data=value)
		frappe.log_error(title="WhatsApp Webhook", message=msg)
		return

	contacts = value.get("contacts", [])
	contact_profile = contacts[0].get("profile", {}) if contacts else {}

	for msg in value.get("messages", []):
		_create_incoming_message(msg, account_name, contact_profile)

	for status in value.get("statuses", []):
		_update_message_status(status, account_name)


def _is_duplicate_delivery(msg: dict, account_name: str) -> bool:
	message_id = msg.get("id")
	if not (message_id and frappe.db.exists("WA Message", {"message_id": message_id})):
		return False
	log(
		"Info",
		"Webhook",
		f"Duplicate webhook delivery for message_id={message_id} ignored",
		account=account_name,
		request_data=msg,
	)
	return True


def _create_incoming_message(msg: dict, account_name: str, contact_profile: dict | None = None) -> None:
	if _is_duplicate_delivery(msg, account_name):
		return

	wa_id = msg.get("from", "")
	profile_name = (contact_profile or {}).get("name", "")

	# Meta's id is a full international number without its plus; left bare, digits that
	# are also a valid local number would be given the site's country code.
	profile = get_or_create_profile(
		phone_number=f"+{wa_id}",
		account_name=account_name,
		profile_name=profile_name or None,
		wa_id=wa_id,
	)
	# Taken before anything is written, so a second delivery from the same sender
	# waits here and then sees the record the first one attached to.
	lock_profile(profile)
	if _is_duplicate_delivery(msg, account_name):
		return

	msg_type = msg.get("type", "text")

	if msg_type == "reaction":
		reaction_data = msg.get("reaction", {})
		content = reaction_data.get("emoji", "")
		context_id = reaction_data.get("message_id")
		reaction_emoji_val = content
	else:
		if msg_type == "text":
			content = msg.get("text", {}).get("body", "")
		elif msg_type == "button":
			content = msg.get("button", {}).get("text", "")
		elif msg_type == "interactive":
			interactive = msg.get("interactive", {})
			button_reply = interactive.get("button_reply", {})
			list_reply = interactive.get("list_reply", {})
			content = button_reply.get("title", "") or list_reply.get("title", "")
		else:
			content = ""
		context_id = msg.get("context", {}).get("id") if msg.get("context") else None
		reaction_emoji_val = None

	media_fields = {}
	if msg_type in ("image", "audio", "document", "video", "sticker"):
		media = msg.get(msg_type, {})
		media_fields = {
			"media_id": media.get("id"),
			"mime_type": media.get("mime_type"),
		}
		if msg_type == "document":
			media_fields["media_url"] = media.get("filename", "")

	timestamp_val = None
	raw_ts = msg.get("timestamp")
	if raw_ts:
		timestamp_val = datetime.datetime.fromtimestamp(int(raw_ts))

	doc = frappe.get_doc(
		{
			"doctype": "WA Message",
			"to": profile,
			"from": msg.get("to"),
			"message": content,
			"whatsapp_account": account_name,
			"direction": "Incoming",
			"status": "Sent",
			"message_id": msg.get("id"),
			"timestamp": timestamp_val,
			"reaction": reaction_emoji_val,
			"context_message_id": context_id,
			**media_fields,
			**flow_response_fields(msg, profile, account_name),
		}
	)
	# Submit incoming messages (don't leave them as drafts) so docstatus is consistent
	# with outgoing messages. before_submit/_send only act on Outgoing, so submitting an
	# incoming message never triggers an API send.
	doc.flags.ignore_permissions = True
	doc.submit()
	account_doc = frappe.get_cached_doc("WA Account", account_name)
	if not account_doc.disabled:
		process_append_actions(doc, trigger_on="Incoming")
		doc.run_notifications("on_receive")

	if not account_doc.disabled and account_doc.get("auto_read_receipts") and doc.get("message_id"):
		settings = frappe.get_single("WA Settings")
		try:
			client = _get_whatsapp_client(account_doc, settings)
			client.mark_as_read(doc.message_id)
		except Exception:
			log(
				"Warning",
				"Webhook",
				f"Failed to send read receipt for {doc.message_id}",
				account=account_name,
				reference_doctype="WA Message",
				reference_docname=doc.name,
				traceback=frappe.get_traceback(),
			)

	log(
		"Info",
		"Webhook",
		f"Incoming {msg_type} message from {wa_id} ({profile_name})",
		account=account_name,
		reference_doctype="WA Message",
		reference_docname=doc.name,
		request_data=msg,
	)


def _update_message_status(status: dict, account_name: str | None = None) -> None:
	message_id = status.get("id")
	if not message_id:
		return

	status_map = {
		"sent": "Sent",
		"delivered": "Delivered",
		"read": "Read",
		"failed": "Failed",
	}
	new_status = status_map.get(status.get("status"), "Pending")

	updates = {"status": new_status}

	conversation = status.get("conversation", {})
	if conversation.get("id"):
		updates["conversation_id"] = conversation["id"]

	errors = status.get("errors", [])
	if errors:
		updates["error_message"] = json.dumps(errors)

	name = frappe.db.get_value("WA Message", {"message_id": message_id}, "name")
	if not name:
		log(
			"Warning",
			"Webhook",
			f"Status update for unknown message_id={message_id} status={new_status}",
			account=account_name,
			response_data=status,
		)
		return

	old_status = frappe.db.get_value("WA Message", name, "status")
	if old_status == new_status:
		return

	frappe.db.set_value("WA Message", name, updates)
	doc = frappe.get_doc("WA Message", name)
	doc.notify_change()
	doc.run_notifications("on_status_update")
	run_server_script_for_doc_event(doc, "on_update")

	log_level = "Warning" if new_status == "Failed" else "Info"
	log(
		log_level,
		"Webhook",
		f"Message {message_id} status changed: {old_status} -> {new_status}",
		account=account_name,
		reference_doctype="WA Message",
		reference_docname=name,
		response_data=status,
	)


def _handle_template_status(value: dict) -> None:
	template_id = value.get("message_template_id")
	if not template_id:
		return

	local_status = normalize_template_status(value.get("status", ""))

	name = frappe.db.get_value("WA Template", {"whatsapp_template_id": template_id}, "name")
	if not name:
		log(
			"Warning",
			"Webhook",
			f"Status update for unknown template_id={template_id} status={local_status}",
			response_data=value,
		)
		return

	old_status = frappe.db.get_value("WA Template", name, "status")
	if old_status == local_status:
		return

	frappe.db.set_value("WA Template", name, "status", local_status)
	doc = frappe.get_doc("WA Template", name)
	if local_status == "Approved":
		doc.run_notifications("on_template_approved")
	elif local_status == "Rejected":
		doc.run_notifications("on_template_rejected")
	run_server_script_for_doc_event(doc, "on_update")

	log(
		"Info",
		"Webhook",
		f"Template {doc.template_name} status changed: {old_status} -> {local_status}",
		reference_doctype="WA Template",
		reference_docname=name,
		response_data=value,
	)
