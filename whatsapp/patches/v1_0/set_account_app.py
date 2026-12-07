import frappe

LEGACY_APPEND_TABLE = "WA Account Append"


def execute():
	hosts = _guarded_apps()
	fallback = hosts[0] if len(hosts) == 1 else "whatsapp"
	targets = append_targets()

	for account in frappe.get_all("WA Account", filters={"app": ("is", "not set")}, pluck="name"):
		apps = [app for app in map(app_of, targets.get(account, [])) if app]
		app = next((app for app in apps if app in hosts), None) or next(iter(apps), None) or fallback
		frappe.db.set_value("WA Account", account, "app", app, update_modified=False)

	frappe.db.delete("Singles", {"doctype": "WA Settings", "field": "default_account"})


def _guarded_apps() -> list[str]:
	"""A host that guards WhatsApp access is the app the site's accounts were set up for."""
	return [
		app for app in frappe.get_installed_apps() if frappe.get_hooks("whatsapp_access_guard", app_name=app)
	]


def append_targets() -> dict[str, list[str]]:
	"""Each account's append targets in row order, read from the old child table, whose DocType
	has no schema file any more."""
	if not frappe.db.table_exists(LEGACY_APPEND_TABLE, cached=False):
		return {}

	targets = {}
	for parent, append_to in frappe.db.sql(
		f"select parent, append_to from `tab{LEGACY_APPEND_TABLE}` where parenttype = 'WA Account' "
		"order by parent, idx, creation, name"
	):
		targets.setdefault(parent, []).append(append_to)
	return targets


def app_of(doctype: str | None) -> str | None:
	module = doctype and frappe.db.get_value("DocType", doctype, "module")
	return module and frappe.db.get_value("Module Def", module, "app_name")
