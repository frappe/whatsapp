# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and Contributors
# See license.txt

import socket
from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase

from whatsapp.whatsapp.api.outbound_url import validate_api_url, validate_outbound_url

RESOLVE = "whatsapp.whatsapp.api.outbound_url.socket.getaddrinfo"


def addresses(*ips):
	return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, 1, 6, "", (ip, 443)) for ip in ips]


class TestValidateOutboundUrl(UnitTestCase):
	def test_meta_api_host_is_accepted_without_a_lookup(self):
		with patch(RESOLVE) as resolve:
			validate_outbound_url("https://graph.facebook.com", "API URL")

		resolve.assert_not_called()

	def test_a_public_https_host_is_accepted(self):
		with patch(RESOLVE, return_value=addresses("157.240.1.1", "2a03:2880:f10c:83:face:b00c:0:25de")):
			validate_outbound_url("https://proxy.example.com/meta", "API URL")

	def test_a_url_that_is_not_https_is_refused(self):
		for url in ("http://graph.facebook.com", "ftp://example.com", "graph.facebook.com", ""):
			with self.subTest(url=url), self.assertRaisesRegex(frappe.ValidationError, "https URL"):
				validate_outbound_url(url, "API URL")

	def test_a_url_that_two_parsers_read_differently_is_refused(self):
		for url in (
			"https://127.0.0.1:9\\@example.com",
			"https://user@proxy.example.com",
			"https://a:b@proxy.example.com",
		):
			with self.subTest(url=url), patch(RESOLVE) as resolve:
				with self.assertRaisesRegex(frappe.ValidationError, "plain https URL"):
					validate_outbound_url(url, "API URL")
			resolve.assert_not_called()

	def test_a_public_address_behind_nat64_is_accepted(self):
		with patch(RESOLVE, return_value=addresses("64:ff9b::9df0:101")):
			validate_outbound_url("https://proxy.example.com", "API URL")

	def test_a_host_with_an_address_that_is_not_public_is_refused(self):
		for ip in (
			"127.0.0.1",
			"10.1.2.3",
			"192.168.1.10",
			"169.254.169.254",
			"100.64.0.1",
			"0.0.0.0",
			"::1",
			"fe80::1",
			"fd00::1",
			"::ffff:127.0.0.1",
			"224.0.0.1",
			"64:ff9b::7f00:1",
			"64:ff9b::a00:5",
			"::7f00:1",
			"::ffff:0:7f00:1",
		):
			with self.subTest(ip=ip), patch(RESOLVE, return_value=addresses("157.240.1.1", ip)):
				with self.assertRaisesRegex(frappe.ValidationError, "public host"):
					validate_outbound_url("https://proxy.example.com", "API URL")

	def test_a_host_that_does_not_resolve_is_refused(self):
		with patch(RESOLVE, side_effect=socket.gaierror), self.assertRaises(frappe.ValidationError):
			validate_outbound_url("https://no-such-host.example", "API URL")

	def test_a_host_with_a_label_too_long_to_look_up_is_refused(self):
		with self.assertRaisesRegex(frappe.ValidationError, "Cannot find the host"):
			validate_outbound_url(f"https://{'a' * 64}.example.com", "API URL")

	def test_a_local_api_url_is_accepted_only_on_a_test_site(self):
		with patch.dict(frappe.conf, {"allow_tests": False}):
			with self.assertRaisesRegex(frappe.ValidationError, "https URL"):
				validate_api_url("http://127.0.0.1:9", "API URL")

		with patch.dict(frappe.conf, {"allow_tests": True}):
			validate_api_url("http://127.0.0.1:9", "API URL")
			# other outbound URLs stay checked
			with self.assertRaisesRegex(frappe.ValidationError, "https URL"):
				validate_outbound_url("http://127.0.0.1:9", "Profile photo URL")
