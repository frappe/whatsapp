# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
import requests
from frappe import _
from frappe.model.document import Document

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
	"WA Log": "account",
}

SETTINGS_DOCTYPES = ("WA Template", "WA Flow", "WA Account", "WA Settings")


class WAAccount(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from whatsapp.whatsapp.doctype.wa_account_append.wa_account_append import WAAccountAppend

		access_token: DF.Password | None
		account_name: DF.Data | None
		app_id: DF.Data | None
		append_actions: DF.Table[WAAccountAppend]
		auto_read_receipts: DF.Check
		business_id: DF.Data | None
		disabled: DF.Check
		phone_id: DF.Data | None
		status: DF.Literal["Active"]
	# end: auto-generated types

	def validate(self):
		self.validate_append_actions()

	def validate_append_actions(self):
		"""Check every mapped fieldname against the doctype the action appends to.

		`Document.set` accepts a name no field has and drops it on insert, so a stale or
		mistyped mapping would otherwise create documents with the value missing and
		nothing to say why. A child table or single target fails later instead, once per
		message, into the log.
		"""
		for action in self.append_actions:
			target_meta = frappe.get_meta(action.append_to)
			validate_list_doctype(target_meta, _("Row #{0}").format(action.idx))
			for slot in APPEND_FIELD_TYPES:
				_validate_mapped_field(action, slot, target_meta)

	def after_insert(self):
		"""Make the first account the default, so a site with one account never has
		to choose one. Later accounts leave the existing default alone."""
		if not frappe.db.get_single_value("WA Settings", "default_account"):
			frappe.db.set_single_value("WA Settings", "default_account", self.name)

	def on_trash(self):
		"""Stop `WhatsApp Settings.default_account` ever naming a deleted account.

		Frappe runs on_trash before its link check (frappe/model/delete_doc.py), so
		clearing the value here is also what lets the last account be deleted at all
		— the Singles link check would otherwise refuse it.
		"""
		if frappe.db.get_single_value("WA Settings", "default_account") != self.name:
			return

		if frappe.db.count("WA Account", {"name": ("!=", self.name)}):
			frappe.throw(
				_(
					"{0} is the default WhatsApp account. Set another account as the default before deleting it."
				).format(self.name)
			)

		frappe.db.set_single_value("WA Settings", "default_account", "")

	def after_delete(self):
		"""Not in on_trash: Frappe's link check runs after it and can still refuse the delete."""
		if not self.business_id or frappe.db.exists("WA Account", {"business_id": self.business_id}):
			return

		try:
			_client_for(self).unsubscribe_app()
		except requests.RequestException as e:
			log("Warning", "API", f"Could not unsubscribe the app from WABA {self.business_id}: {e}")
			frappe.msgprint(
				_(
					"The account is deleted, but Meta still sends its webhooks to this site: {0}. Remove the app from the WhatsApp Business Account in Meta Business Manager."
				).format(e),
				indicator="orange",
				alert=True,
			)


def _validate_mapped_field(action, slot: str, target_meta) -> None:
	if fieldname := action.get(slot):
		validate_mapped_field(
			target_meta,
			fieldname,
			APPEND_FIELD_TYPES[slot],
			where=_("Row #{0}").format(action.idx),
			label=_(frappe.get_meta(action.doctype).get_label(slot)),
		)


@frappe.whitelist()
def get_append_field_options(target_doctype: str = "", slot: str = "", txt: str = "") -> list[dict]:
	"""Fields on `target_doctype` an append action can write its `slot` value into.

	Feeds the autocomplete on each append action row, so the options are those of the
	doctype that row appends to, not of every row's doctype.
	"""
	frappe.has_permission("WA Account", "write", throw=True)

	if not target_doctype or slot not in APPEND_FIELD_TYPES:
		return []

	frappe.has_permission(target_doctype, "read", throw=True)
	return field_options(target_doctype, APPEND_FIELD_TYPES[slot], txt)


@frappe.whitelist()
def get_managed_append_doctypes() -> list[str]:
	frappe.has_permission("WA Account", "read", throw=True)
	return get_managed_doctypes()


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
		frappe.throw(_("Set the Business ID (WABA ID) first"))
	return account_doc


def _accounts_sharing_waba(account_doc) -> list[str]:
	return frappe.get_all(
		"WA Account",
		filters={"business_id": account_doc.business_id, "name": ("!=", account_doc.name)},
		pluck="account_name",
		order_by="account_name",
	)


def _client_for(account_doc):
	return _get_whatsapp_client(account_doc, frappe.get_single("WA Settings"))
