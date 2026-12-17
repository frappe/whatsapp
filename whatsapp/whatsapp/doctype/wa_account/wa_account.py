# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import mimetypes

import frappe
import requests
from frappe import _
from frappe.core.doctype.file.utils import get_content_hash
from frappe.model.document import Document

from whatsapp.whatsapp.api.outbound_url import validate_outbound_url
from whatsapp.whatsapp.api.utils import get_managed_doctypes, log, run_access_guards
from whatsapp.whatsapp.doctype.wa_message.wa_message import _get_whatsapp_client
from whatsapp.whatsapp.mapping import field_options, validate_list_doctype, validate_mapped_field

# Which fieldtypes can hold the value an append action writes into each mapping slot.
# Drives both the pickers in the grid and the check on save.
APPEND_FIELD_TYPES = {
	"message_field": ("Data", "Small Text", "Text", "Long Text", "Text Editor"),
	"sender_field": ("Data", "Phone", "Small Text", "Text"),
	"sender_name_field": ("Data", "Small Text", "Text"),
	"timestamp_field": ("Date", "Datetime"),
}

ACCOUNT_LINK_FIELDS = {
	"WA Message": "whatsapp_account",
	"WA Profile": "whatsapp_account",
	"WA Template": "whatsapp_account",
}

SETTINGS_DOCTYPES = ("WA Template", "WA Flow", "WA Account", "WA Settings")


class WAAccount(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		access_token: DF.Password | None
		account_name: DF.Data | None
		app: DF.Data
		app_id: DF.Data | None
		append_to: DF.Link | None
		auto_read_receipts: DF.Check
		business_id: DF.Data | None
		disabled: DF.Check
		display_phone_number: DF.Data | None
		is_default: DF.Check
		message_field: DF.Autocomplete | None
		phone_id: DF.Data
		profile_photo: DF.AttachImage | None
		sender_field: DF.Autocomplete | None
		sender_name_field: DF.Autocomplete | None
		status: DF.Literal["Active"]
		timestamp_field: DF.Autocomplete | None
	# end: auto-generated types

	def validate(self):
		self._validate_app()
		if self.append_to:
			self._validate_append_to()
		if self.disabled:
			self.is_default = 0

	def on_update(self):
		if self.is_default:
			self._clear_other_defaults()
		if self.access_token and (
			self.has_value_changed("phone_id") or self.has_value_changed("access_token")
		):
			frappe.enqueue_doc(self.doctype, self.name, "refresh_profile", enqueue_after_commit=True)

	def _validate_app(self):
		if self.app not in frappe.get_installed_apps():
			frappe.throw(_("App {0} is not installed on this site.").format(self.app))

	def _clear_other_defaults(self):
		frappe.db.set_value(
			"WA Account",
			{"app": self.app, "is_default": 1, "name": ["!=", self.name]},
			"is_default",
			0,
		)

	def _validate_append_to(self):
		"""`Document.set` accepts a name no field has and drops it on insert, so a stale or
		mistyped mapping would otherwise create records with the value missing and nothing
		to say why."""
		where = _("Append action")
		target_meta = frappe.get_meta(self.append_to)
		validate_list_doctype(target_meta, where)
		self._validate_append_to_permission(where)
		for slot in APPEND_FIELD_TYPES:
			if fieldname := self.get(slot):
				validate_mapped_field(
					target_meta,
					fieldname,
					APPEND_FIELD_TYPES[slot],
					where=where,
					label=_(self.meta.get_label(slot)),
				)

	def _validate_append_to_permission(self, where: str):
		"""Saving an account checks create permission on its Append to DocType."""
		if self.flags.ignore_permissions or not self.has_value_changed("append_to"):
			return
		if not frappe.has_permission(self.append_to, "create"):
			frappe.throw(
				_("{0}: you cannot create {1} records").format(where, _(self.append_to)),
				frappe.PermissionError,
			)

	def refresh_profile(self):
		client = _client_for(self)
		try:
			number = client.get_phone_number().get("display_phone_number")
			profiles = client.get_business_profile().get("data") or [{}]
			photo = download_photo(profiles[0].get("profile_picture_url"))
		except (requests.RequestException, frappe.ValidationError) as e:
			log("Warning", "API", f"Could not refresh the profile of {self.name}: {e}", account=self.name)
			return

		previous = self._stored_photo()
		stored_url = self._store_photo(photo, previous)
		# no `modified` bump, so a refresh never makes an open form report the account changed under it
		self.db_set({"display_phone_number": number, "profile_photo": stored_url}, update_modified=False)
		# deleted only now: Frappe refuses to delete a File the account's field still points to
		if previous and previous.file_url != stored_url:
			frappe.delete_doc("File", previous.name, ignore_permissions=True)

	def _stored_photo(self):
		return frappe.db.get_value(
			"File",
			{
				"attached_to_doctype": self.doctype,
				"attached_to_name": self.name,
				"attached_to_field": "profile_photo",
			},
			["name", "file_url", "content_hash"],
			as_dict=True,
		)

	def _store_photo(self, photo, previous) -> str | None:
		"""Meta's photo link expires, so the image itself is kept. Public: it is the business's
		WhatsApp profile picture, and the number chooser shows it to users who cannot read accounts."""
		if not photo:
			return None
		if previous and previous.content_hash == get_content_hash(photo.content):
			return previous.file_url

		content_type = photo.headers.get("Content-Type", "").split(";")[0]
		extension = mimetypes.guess_extension(content_type) or ".jpg"
		return (
			frappe.get_doc(
				doctype="File",
				file_name=f"{frappe.scrub(self.name)}-profile{extension}",
				attached_to_doctype=self.doctype,
				attached_to_name=self.name,
				attached_to_field="profile_photo",
				is_private=0,
				content=photo.content,
			)
			.insert(ignore_permissions=True)
			.file_url
		)

	def after_delete(self):
		"""Not in on_trash: Frappe's link check runs after it and can still refuse the delete."""
		if not self.business_id or frappe.db.exists("WA Account", {"business_id": self.business_id}):
			return
		# With no token, this site never subscribed the app, so there is nothing to stop.
		if not self.get_password("access_token", raise_exception=False):
			return

		try:
			_client_for(self).unsubscribe_app()
		except requests.RequestException as e:
			log("Warning", "API", f"Could not unsubscribe the app from WABA {self.business_id}: {e}")
			frappe.msgprint(
				_(
					"The account is deleted, but Meta still sends its webhooks to this site: {0}. Remove the app from the WhatsApp Business Account in Meta Business Manager."
				).format(str(e)),
				indicator="orange",
				alert=True,
			)


def refresh_all_profiles() -> None:
	for name in frappe.get_all("WA Account", filters={"disabled": 0}, pluck="name"):
		frappe.get_doc("WA Account", name).refresh_profile()


@frappe.whitelist()
def get_append_field_options(target_doctype: str = "", slot: str = "", txt: str = "") -> list[dict]:
	frappe.has_permission("WA Account", "write", throw=True)

	if not target_doctype or slot not in APPEND_FIELD_TYPES:
		return []

	frappe.has_permission(target_doctype, "read", throw=True)
	return field_options(target_doctype, APPEND_FIELD_TYPES[slot], txt)


@frappe.whitelist()
def get_append_fields(target_doctype: str) -> dict[str, list[dict]]:
	"""The fields each append action picker can map to, for all four pickers at once."""
	frappe.has_permission("WA Account", "write", throw=True)
	frappe.has_permission(target_doctype, "read", throw=True)
	return {
		slot: field_options(target_doctype, fieldtypes) for slot, fieldtypes in APPEND_FIELD_TYPES.items()
	}


@frappe.whitelist()
def get_managed_append_doctypes(app: str | None = None) -> list[str]:
	"""Doctypes other apps create records for themselves; `app`'s own stay choosable in its account form."""
	frappe.has_permission("WA Account", "read", throw=True)
	own = frappe.get_hooks("whatsapp_managed_doctypes", app_name=app) if app else []
	return [doctype for doctype in get_managed_doctypes() if doctype not in own]


@frappe.whitelist()
def check_webhook_subscription(account: str) -> dict:
	"""Ask Meta which apps are subscribed to this account's WABA.

	Webhook events only arrive for a WABA that has the app subscribed, which the
	dashboard's webhook verification step does not do by itself.
	"""
	frappe.has_permission("WA Account", "write", throw=True)
	account_doc = _account_with_waba(account)

	try:
		response = _client_for(account_doc).get_subscribed_apps()
	except requests.RequestException as e:
		frappe.throw(_("Meta rejected the request: {0}").format(str(e)))

	apps = [entry.get("whatsapp_business_api_data", {}) for entry in response.get("data", [])]
	app_ids = {app.get("id") for app in apps}
	return {
		"subscribed_apps": apps,
		"subscribed": account_doc.app_id in app_ids if account_doc.app_id else bool(app_ids),
		"shared_with": _accounts_sharing_waba(account_doc),
	}


@frappe.whitelist(methods=["POST"])
def subscribe_webhook(account: str) -> dict:
	"""Subscribe the app behind the access token to this account's WABA, then re-check."""
	frappe.has_permission("WA Account", "write", throw=True)
	account_doc = _account_with_waba(account)

	try:
		_client_for(account_doc).subscribe_app()
	except requests.RequestException as e:
		frappe.throw(_("Meta rejected the subscription: {0}").format(str(e)))

	return check_webhook_subscription(account)


@frappe.whitelist(methods=["POST"])
def unsubscribe_webhook(account: str) -> dict:
	"""Remove the app from this account's WABA, which stops webhooks for every account on it."""
	frappe.has_permission("WA Account", "write", throw=True)
	account_doc = _account_with_waba(account)

	try:
		_client_for(account_doc).unsubscribe_app()
	except requests.RequestException as e:
		frappe.throw(_("Meta refused to remove the subscription: {0}").format(str(e)))

	return check_webhook_subscription(account)


@frappe.whitelist(methods=["POST"])
def ensure_webhook_subscription(account: str) -> dict:
	"""Subscribe the app when it is not, for a save that changed the account's credentials.

	Runs after the save has committed, so a failure comes back as `error` rather than a
	throw: the account is saved either way, and the form shows what is left to fix.
	"""
	try:
		result = check_webhook_subscription(account)
		if result["subscribed"]:
			return {**result, "action": "none"}
		return {**subscribe_webhook(account), "action": "subscribed"}
	except frappe.ValidationError as e:
		if isinstance(e, frappe.PermissionError):
			raise
		frappe.clear_messages()
		return {
			"subscribed": False,
			"subscribed_apps": [],
			"shared_with": [],
			"action": "none",
			"error": str(e),
		}


@frappe.whitelist(methods=["POST"])
def set_default_account(account: str) -> None:
	run_access_guards()
	account_doc = frappe.get_doc("WA Account", account)
	account_doc.is_default = 1
	account_doc.save()


@frappe.whitelist()
def get_account_usage(account: str) -> dict[str, int]:
	"""Count what still links to an account, so a refused delete can say why up front."""
	run_access_guards()
	frappe.has_permission("WA Account", "read", throw=True)
	return {
		doctype: frappe.db.count(doctype, {fieldname: account})
		for doctype, fieldname in ACCOUNT_LINK_FIELDS.items()
	}


@frappe.whitelist()
def get_settings_permissions() -> dict[str, dict[str, bool]]:
	"""What the settings panel may show and edit, one entry per tab's doctype."""
	run_access_guards()
	return {
		doctype: {ptype: bool(frappe.has_permission(doctype, ptype)) for ptype in ("read", "write")}
		for doctype in SETTINGS_DOCTYPES
	}


def _account_with_waba(account: str):
	account_doc = frappe.get_doc("WA Account", account)
	account_doc.check_permission("write")
	if not account_doc.business_id:
		frappe.throw(_("Set the Messaging ID (WABA ID) first"))
	return account_doc


def _accounts_sharing_waba(account_doc) -> list[str]:
	return frappe.get_all(
		"WA Account",
		filters={"business_id": account_doc.business_id, "name": ("!=", account_doc.name)},
		pluck="account_name",
		order_by="account_name",
	)


def download_photo(url: str | None) -> requests.Response | None:
	"""Download a profile photo from the URL Meta gave, which must be a public https host."""
	if not url:
		return None
	validate_outbound_url(url, _("Profile photo URL"))
	# a redirect could lead to a host the check above never saw
	photo = requests.get(url, timeout=30, allow_redirects=False)
	photo.raise_for_status()
	if photo.is_redirect:
		raise requests.TooManyRedirects(_("Profile photo URL redirected"))
	return photo


def _client_for(account_doc):
	return _get_whatsapp_client(account_doc, frappe.get_single("WA Settings"))
