from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from whatsapp.patches.v1_0.move_api_version_to_v26 import execute


class IntegrationTestMoveApiVersionToV26(IntegrationTestCase):
	def test_the_old_default_moves_to_v26(self):
		set_version("v23.0")

		execute()

		self.assertEqual(stored_version(), "v26.0")

	def test_an_empty_version_gets_v26(self):
		set_version("")

		execute()

		self.assertEqual(stored_version(), "v26.0")

	def test_a_hand_set_version_is_kept(self):
		for version in ("v22.0", "v24.0", "v27.0"):
			set_version(version)

			execute()

			self.assertEqual(stored_version(), version)

	def test_v26_is_left_alone(self):
		set_version("v26.0")

		with patch.object(frappe.db, "set_single_value") as write:
			execute()

		write.assert_not_called()
		self.assertEqual(stored_version(), "v26.0")


def set_version(version: str) -> None:
	frappe.db.set_single_value("WA Settings", "whatsapp_api_version", version)


def stored_version() -> str | None:
	return frappe.db.get_single_value("WA Settings", "whatsapp_api_version", cache=False)
