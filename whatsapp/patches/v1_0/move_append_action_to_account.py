import frappe

from whatsapp.patches.v1_0.set_account_app import LEGACY_APPEND_TABLE, app_of
from whatsapp.whatsapp.api.utils import log

MAPPING_FIELDS = ("sender_field", "sender_name_field", "message_field", "timestamp_field")


def execute():
	"""An account now appends incoming messages to one doctype: an Incoming or Both row moves
	onto the account, preferring one of the account's own app, and every other row is dropped
	with a warning."""
	if not frappe.db.table_exists(LEGACY_APPEND_TABLE, cached=False):
		return

	rows = frappe.db.sql(
		f"select * from `tab{LEGACY_APPEND_TABLE}` "
		"where parenttype = 'WA Account' and parent in (select name from `tabWA Account` where ifnull(append_to, '') = '') "
		"order by parent, idx, creation, name",
		as_dict=True,
	)
	by_account = {}
	for row in rows:
		by_account.setdefault(row.parent, []).append(row)

	for account, account_rows in by_account.items():
		kept = _row_to_keep(account, account_rows)
		if kept:
			values = {"append_to": kept.append_to, **{field: kept.get(field) for field in MAPPING_FIELDS}}
			frappe.db.set_value("WA Account", account, values, update_modified=False)
		for row in account_rows:
			if row is not kept:
				_warn_dropped(row)

	frappe.db.sql_ddl(f"drop table `tab{LEGACY_APPEND_TABLE}`")


def _row_to_keep(account: str, rows: list):
	incoming = [row for row in rows if row.trigger_on in ("Incoming", "Both")]
	own_app = frappe.db.get_value("WA Account", account, "app")
	return next((row for row in incoming if app_of(row.append_to) == own_app), None) or next(
		iter(incoming), None
	)


def _warn_dropped(row) -> None:
	log(
		"Warning",
		"System",
		f"Dropped the {row.trigger_on} append action to {row.append_to} on {row.parent}: an account "
		"now appends incoming messages to one doctype.",
		account=row.parent,
	)
