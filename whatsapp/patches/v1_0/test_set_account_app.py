from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from whatsapp.patches.v1_0.set_account_app import execute
from whatsapp.patches.v1_0.test_inactive_to_disabled import make_account
from whatsapp.patches.v1_0.test_move_append_action_to_account import add_legacy_row, use_legacy_append_table


class IntegrationTestSetAccountApp(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		use_legacy_append_table(cls)

	def test_app_comes_from_the_first_append_target(self):
		account = account_without_app("_Test App From Target")
		add_legacy_row(account, 2, append_to="Note", trigger_on="Incoming")
		add_legacy_row(account, 1, append_to="ToDo", trigger_on="Outgoing")

		execute()
		execute()

		self.assertEqual(frappe.db.get_value("WA Account", account, "app"), "frappe")

	def test_a_row_of_a_guarding_host_wins_over_an_earlier_one(self):
		account = account_without_app("_Test App From Host Row")
		add_legacy_row(account, 1, name="_test_row_a", append_to="ToDo", trigger_on="Incoming")
		add_legacy_row(account, 1, name="_test_row_b", append_to="WA Log", trigger_on="Incoming")

		with patch("frappe.get_hooks", side_effect=hooks_where_whatsapp_has_a_guard):
			execute()

		self.assertEqual(frappe.db.get_value("WA Account", account, "app"), "whatsapp")

	def test_without_rows_the_only_app_with_an_access_guard_owns_it(self):
		account = account_without_app("_Test App From Guard")

		with patch("frappe.get_hooks", side_effect=hooks_where_frappe_has_a_guard):
			execute()

		self.assertEqual(frappe.db.get_value("WA Account", account, "app"), "frappe")

	def test_without_rows_or_a_single_guard_it_is_a_whatsapp_account(self):
		account = account_without_app("_Test App Fallback")

		with patch("frappe.get_hooks", return_value=[]):
			execute()

		self.assertEqual(frappe.db.get_value("WA Account", account, "app"), "whatsapp")

	def test_an_account_with_an_app_keeps_it(self):
		account = make_account("_Test App Kept")
		frappe.db.set_value("WA Account", account, "app", "frappe")
		add_legacy_row(account, 1, append_to="Note", trigger_on="Incoming")

		execute()

		self.assertEqual(frappe.db.get_value("WA Account", account, "app"), "frappe")

	def test_the_stale_default_account_value_is_removed(self):
		frappe.db.sql(
			"insert into `tabSingles` (`doctype`, `field`, `value`) values ('WA Settings', 'default_account', 'x')"
		)

		execute()

		self.assertFalse(frappe.db.exists("Singles", {"doctype": "WA Settings", "field": "default_account"}))


def account_without_app(name: str) -> str:
	account = make_account(name)
	frappe.db.set_value("WA Account", account, "app", None)
	return account


def hooks_where_frappe_has_a_guard(hook=None, default=None, app_name=None):
	return ["frappe.guard"] if hook == "whatsapp_access_guard" and app_name == "frappe" else []


def hooks_where_whatsapp_has_a_guard(hook=None, default=None, app_name=None):
	return ["whatsapp.guard"] if hook == "whatsapp_access_guard" and app_name == "whatsapp" else []
