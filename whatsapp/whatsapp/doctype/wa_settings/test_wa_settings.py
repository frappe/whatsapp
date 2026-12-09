# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and Contributors
# See license.txt

import frappe
from frappe.tests import IntegrationTestCase

from whatsapp.patches.v1_0.encrypt_webhook_secret import execute as encrypt_webhook_secret


class IntegrationTestWhatsAppSetting(IntegrationTestCase):
	def test_webhook_secret_saved_before_it_was_a_password_moves_to_the_encrypted_store(self):
		frappe.db.set_single_value("WA Settings", "webhook_secret", "plain_app_secret")

		encrypt_webhook_secret()
		encrypt_webhook_secret()

		self.assertEqual(frappe.db.get_single_value("WA Settings", "webhook_secret"), "*" * 16)
		settings = frappe.get_single("WA Settings")
		self.assertEqual(settings.get_password("webhook_secret"), "plain_app_secret")
