import frappe
from frappe.utils.password import set_encrypted_password


def execute():
	"""Move a plaintext WA Settings webhook secret into the encrypted `__Auth` store, now that it is a Password field."""
	secret = frappe.db.get_single_value("WA Settings", "webhook_secret")
	if not secret or set(secret) == {"*"}:
		return
	set_encrypted_password("WA Settings", "WA Settings", secret, "webhook_secret")
	frappe.db.set_single_value("WA Settings", "webhook_secret", "*" * len(secret))
