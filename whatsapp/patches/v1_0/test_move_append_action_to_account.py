from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from whatsapp.patches.v1_0.move_append_action_to_account import execute
from whatsapp.patches.v1_0.test_inactive_to_disabled import make_account

LEGACY_TABLE = "tabWA Account Append"
LEGACY_COLUMNS = (
	"creation",
	"append_to",
	"trigger_on",
	"message_field",
	"sender_field",
	"sender_name_field",
	"timestamp_field",
)


class IntegrationTestMoveAppendActionToAccount(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		use_legacy_append_table(cls)

	def setUp(self):
		super().setUp()
		drop = patch.object(frappe.db, "sql_ddl")
		self.sql_ddl = drop.start()
		self.addCleanup(drop.stop)

	def test_the_first_incoming_row_becomes_the_accounts_append_to(self):
		account = make_account("_Test Move Mixed Rows")
		add_legacy_row(account, 1, append_to="Note", trigger_on="Outgoing")
		add_legacy_row(
			account, 2, append_to="ToDo", trigger_on="Both", message_field="description", sender_field="role"
		)
		add_legacy_row(account, 3, append_to="Event", trigger_on="Incoming")

		execute()

		self.assertEqual(
			frappe.db.get_value(
				"WA Account", account, ["append_to", "message_field", "sender_field", "sender_name_field"]
			),
			("ToDo", "description", "role", None),
		)
		self.assertEqual(dropped_warnings(account), 2)

		execute()

		self.assertEqual(frappe.db.get_value("WA Account", account, "append_to"), "ToDo")
		self.assertEqual(dropped_warnings(account), 2)

	def test_an_outgoing_only_row_is_dropped_with_a_warning(self):
		account = make_account("_Test Move Outgoing Only")
		add_legacy_row(account, 1, append_to="ToDo", trigger_on="Outgoing")

		execute()

		self.assertIsNone(frappe.db.get_value("WA Account", account, "append_to"))
		self.assertEqual(dropped_warnings(account), 1)

	def test_an_account_already_moved_is_left_alone(self):
		account = make_account("_Test Move Already Moved")
		frappe.db.set_value("WA Account", account, "append_to", "Note")
		add_legacy_row(account, 1, append_to="ToDo", trigger_on="Incoming")

		execute()

		self.assertEqual(frappe.db.get_value("WA Account", account, "append_to"), "Note")
		self.assertEqual(dropped_warnings(account), 0)

	def test_a_row_of_the_accounts_own_app_wins_over_an_earlier_one(self):
		account = make_account("_Test Move Own App")
		add_legacy_row(account, 1, name="_test_row_a", append_to="ToDo", trigger_on="Incoming")
		add_legacy_row(account, 1, name="_test_row_b", append_to="WA Log", trigger_on="Incoming")

		execute()

		self.assertEqual(frappe.db.get_value("WA Account", account, "append_to"), "WA Log")
		self.assertEqual(dropped_warnings(account), 1)

	def test_the_old_table_is_dropped(self):
		execute()

		self.sql_ddl.assert_called_once_with(f"drop table `{LEGACY_TABLE}`")


def use_legacy_append_table(test_class) -> None:
	"""Give the test the old child table, as a site that has not run the move patch still has it."""
	if frappe.db.table_exists("WA Account Append", cached=False):
		return
	columns = ", ".join(f"`{column}` varchar(140)" for column in LEGACY_COLUMNS)
	frappe.db.sql_ddl(
		f"create table `{LEGACY_TABLE}` (`name` varchar(140) primary key, `parent` varchar(140), "
		f"`parenttype` varchar(140), `parentfield` varchar(140), `idx` int not null default 0, {columns})"
	)
	test_class.addClassCleanup(_drop_legacy_append_table)


def add_legacy_row(account: str, idx: int, **values) -> None:
	row = {
		"name": frappe.generate_hash(length=10),
		"parent": account,
		"parenttype": "WA Account",
		"parentfield": "append_actions",
		"idx": idx,
		**values,
	}
	frappe.db.sql(
		f"insert into `{LEGACY_TABLE}` ({', '.join(f'`{key}`' for key in row)}) "
		f"values ({', '.join(['%s'] * len(row))})",
		tuple(row.values()),
	)


def dropped_warnings(account: str) -> int:
	return frappe.db.count(
		"WA Log", {"account": account, "level": "Warning", "message": ("like", "Dropped%")}
	)


def _drop_legacy_append_table():
	frappe.db.rollback()
	frappe.db.sql_ddl(f"drop table if exists `{LEGACY_TABLE}`")
