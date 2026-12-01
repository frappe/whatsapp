import frappe


def execute():
	frappe.db.set_value(
		"WA Account", {"status": "Inactive"}, {"disabled": 1, "status": "Active"}, update_modified=False
	)
