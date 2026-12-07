import frappe
from frappe.tests import IntegrationTestCase

from whatsapp.patches.v1_0.inactive_to_disabled import execute


class IntegrationTestInactiveToDisabled(IntegrationTestCase):
	def test_inactive_accounts_become_disabled_and_active(self):
		inactive = make_account("_Test Inactive Account")
		active = make_account("_Test Active Account")
		frappe.db.set_value("WA Account", inactive, "status", "Inactive")

		execute()
		execute()

		self.assertEqual(frappe.db.get_value("WA Account", inactive, ["status", "disabled"]), ("Active", 1))
		self.assertEqual(frappe.db.get_value("WA Account", active, ["status", "disabled"]), ("Active", 0))


def make_account(name: str) -> str:
	return (
		frappe.get_doc(
			doctype="WA Account", app="whatsapp", account_name=name, phone_id=name, access_token="test"
		)
		.insert()
		.name
	)
