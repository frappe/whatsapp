# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and Contributors
# See license.txt

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from whatsapp.patches.v1_0.encrypt_webhook_secret import execute as encrypt_webhook_secret

RESOLVE = "whatsapp.whatsapp.api.outbound_url.socket.getaddrinfo"


class IntegrationTestWhatsAppSetting(IntegrationTestCase):
	def test_webhook_secret_saved_before_it_was_a_password_moves_to_the_encrypted_store(self):
		frappe.db.set_single_value("WA Settings", "webhook_secret", "plain_app_secret")

		encrypt_webhook_secret()
		encrypt_webhook_secret()

		self.assertEqual(frappe.db.get_single_value("WA Settings", "webhook_secret"), "*" * 16)
		settings = frappe.get_single("WA Settings")
		self.assertEqual(settings.get_password("webhook_secret"), "plain_app_secret")


class IntegrationTestWhatsAppApiUrl(IntegrationTestCase):
	"""The WhatsApp API URL must be a plain https URL on a public host."""

	def setUp(self):
		super().setUp()
		# a test site may use a local mock of Meta; these tests are about every other site
		self.enterContext(patch.dict(frappe.conf, {"allow_tests": False}))

	def _save_url(self, url):
		settings = frappe.get_single("WA Settings")
		settings.whatsapp_api_url = url
		settings.save()

	def test_meta_api_url_is_accepted(self):
		self._save_url("https://graph.facebook.com")

		self.assertEqual(
			frappe.db.get_single_value("WA Settings", "whatsapp_api_url"), "https://graph.facebook.com"
		)

	def test_a_url_that_is_not_https_is_refused(self):
		with self.assertRaisesRegex(frappe.ValidationError, "https URL"):
			self._save_url("http://graph.facebook.com")

	def test_a_url_on_a_private_host_is_refused(self):
		with patch(RESOLVE, return_value=[(2, 1, 6, "", ("192.168.1.10", 443))]):
			with self.assertRaisesRegex(frappe.ValidationError, "public host"):
				self._save_url("https://proxy.example.com")

	def test_an_unchanged_url_is_not_checked_again(self):
		frappe.db.set_single_value("WA Settings", "whatsapp_api_url", "http://legacy.example.com")
		settings = frappe.get_single("WA Settings")
		settings.whatsapp_api_version = "v26.0"

		with patch(RESOLVE) as resolve:
			settings.save()

		resolve.assert_not_called()
