import frappe

PAST_DEFAULTS = ("v23.0",)


def execute():
	"""Move a `WA Settings` API version that was never changed from the default to v26.0.

	A version that an admin set by hand stays as it is.
	"""
	version = frappe.db.get_single_value("WA Settings", "whatsapp_api_version", cache=False)
	if version and version not in PAST_DEFAULTS:
		return

	frappe.db.set_single_value("WA Settings", "whatsapp_api_version", "v26.0", update_modified=False)
