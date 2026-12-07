import frappe
from frappe.tests import IntegrationTestCase

from whatsapp.patches.v1_0.dedupe_account_phone_ids import execute
from whatsapp.patches.v1_0.test_inactive_to_disabled import make_account


class IntegrationTestDedupeAccountPhoneIds(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# The patch runs before the unique index exists, so the test needs a table without it.
		frappe.db.sql_ddl("alter table `tabWA Account` drop index if exists `phone_id`")
		cls.addClassCleanup(_restore_unique_index)

	def test_a_shared_phone_id_stays_on_the_oldest_account(self):
		oldest = make_account("_Test Dedupe Oldest")
		newer = make_account("_Test Dedupe Newer")
		other = make_account("_Test Dedupe Other")
		for name in (oldest, newer):
			frappe.db.set_value("WA Account", name, "phone_id", "_test_shared_phone_id")
		frappe.db.set_value("WA Account", oldest, "creation", "2025-01-01 00:00:00")
		frappe.db.set_value("WA Account", newer, "creation", "2025-06-01 00:00:00")

		execute()
		execute()

		self.assertEqual(
			frappe.db.get_value("WA Account", oldest, ["phone_id", "disabled"]), ("_test_shared_phone_id", 0)
		)
		self.assertEqual(frappe.db.get_value("WA Account", newer, ["phone_id", "disabled"]), (None, 1))
		self.assertEqual(frappe.db.get_value("WA Account", other, "phone_id"), other)
		self.assertEqual(
			frappe.db.count(
				"WA Log", {"account": newer, "level": "Warning", "message": ("like", f"%{oldest}%")}
			),
			1,
		)

	def test_blank_phone_ids_become_null(self):
		first = make_account("_Test Dedupe Blank One")
		second = make_account("_Test Dedupe Blank Two")
		for name in (first, second):
			frappe.db.set_value("WA Account", name, "phone_id", "")

		execute()

		self.assertEqual(frappe.db.get_value("WA Account", first, ["phone_id", "disabled"]), (None, 0))
		self.assertEqual(frappe.db.get_value("WA Account", second, ["phone_id", "disabled"]), (None, 0))


def _restore_unique_index():
	frappe.db.rollback()
	frappe.db.sql_ddl("alter table `tabWA Account` add unique index if not exists `phone_id` (`phone_id`)")
