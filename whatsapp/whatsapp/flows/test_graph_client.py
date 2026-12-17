# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and Contributors
# See license.txt

from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase
from requests import HTTPError

from whatsapp.whatsapp.api.whatsapp import WhatsApp
from whatsapp.whatsapp.flows.meta_fixtures import flow_list, flow_row

REQUESTS = "whatsapp.whatsapp.api.whatsapp.requests"
RESOLVE = "whatsapp.whatsapp.api.outbound_url.socket.getaddrinfo"
PUBLIC_HOST = [(2, 1, 6, "", ("157.240.1.1", 443))]
PRIVATE_HOST = [(2, 1, 6, "", ("10.0.0.5", 443))]


def response(body: dict | None = None, text: str = "", status: int = 200) -> MagicMock:
	return MagicMock(
		json=MagicMock(return_value=body), text=text, status_code=status, is_redirect=300 <= status < 400
	)


class IntegrationTestFlowGraphCalls(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		self.client = WhatsApp(
			frappe._dict(business_id="waba_1", app_id="app", access_token="secret", phone_number_id="phone")
		)

	def test_get_flows_follows_the_paging_cursor_to_the_last_page(self):
		with patch(REQUESTS) as requests:
			requests.request.side_effect = [
				response(flow_list(flow_row("1", "First"), after="CURSOR_2")),
				response(flow_list(flow_row("2", "Second"))),
			]

			flows = self.client.get_flows()

		self.assertEqual([flow["id"] for flow in flows], ["1", "2"])
		first_call, second_call = requests.request.call_args_list
		self.assertTrue(first_call.args[1].endswith("/waba_1/flows"))
		self.assertEqual(second_call.kwargs["params"], {"after": "CURSOR_2"})

	def test_the_flow_json_is_downloaded_from_the_presigned_url_without_the_access_token(self):
		with patch(REQUESTS) as requests, patch(RESOLVE, return_value=PUBLIC_HOST):
			requests.request.return_value = response(text='{"version": "7.3", "screens": []}')

			flow_json = self.client.download_flow_json("https://scontent.xx.fbcdn.net/flow.json?sig=1")

		self.assertEqual(flow_json, '{"version": "7.3", "screens": []}')
		self.assertNotIn("secret", str(requests.request.call_args))
		self.assertFalse(requests.request.call_args.kwargs["allow_redirects"])

	def test_the_flow_json_is_not_downloaded_from_a_private_or_plain_http_host(self):
		cases = [
			("https://cdn.example.com/flow.json", PRIVATE_HOST),
			("http://scontent.xx.fbcdn.net/flow.json", PUBLIC_HOST),
		]
		for url, host in cases:
			with self.subTest(url=url), patch(REQUESTS) as requests, patch(RESOLVE, return_value=host):
				with self.assertRaises(frappe.ValidationError):
					self.client.download_flow_json(url)
				requests.request.assert_not_called()

	def test_a_redirect_from_the_api_is_refused_and_its_body_is_not_logged(self):
		with patch(REQUESTS) as requests, patch("whatsapp.whatsapp.api.utils.log") as log:
			requests.HTTPError = HTTPError
			requests.request.return_value = response(text="internal reply", status=302)

			with self.assertRaisesRegex(HTTPError, "redirect"):
				self.client.get_flow("7001")

		self.assertFalse(requests.request.call_args.kwargs["allow_redirects"])
		self.assertNotIn("internal reply", str(log.call_args_list))

	def test_an_api_url_saved_before_the_checks_is_refused_when_a_call_is_made(self):
		client = WhatsApp(
			frappe._dict(
				business_id="waba_1",
				app_id="app",
				access_token="secret",
				phone_number_id="phone",
				base_url="https://proxy.example.com",
			)
		)
		with (
			patch(REQUESTS) as requests,
			patch(RESOLVE, return_value=PRIVATE_HOST),
			patch.dict(frappe.conf, {"allow_tests": False}),
		):
			with self.assertRaisesRegex(frappe.ValidationError, "public host"):
				client.get_flow("7001")

		requests.request.assert_not_called()

	def test_flow_json_is_uploaded_as_a_multipart_flow_json_asset(self):
		with patch(REQUESTS) as requests:
			requests.request.return_value = response({"success": True, "validation_errors": []})

			self.client.update_flow_json("7001", '{"screens": []}')

		call = requests.request.call_args
		self.assertTrue(call.args[1].endswith("/7001/assets"))
		self.assertEqual(
			call.kwargs["files"],
			{
				"file": ("flow.json", '{"screens": []}', "application/json"),
				"name": (None, "flow.json"),
				"asset_type": (None, "FLOW_JSON"),
			},
		)
		self.assertNotIn("Content-Type", call.kwargs["headers"])

	def test_a_flow_is_created_on_the_business_account_with_only_the_fields_given(self):
		with patch(REQUESTS) as requests:
			requests.request.return_value = response({"id": "7002"})

			created = self.client.create_flow("Lead form", ["LEAD_GENERATION"], clone_flow_id="7001")

		self.assertEqual(created, {"id": "7002"})
		call = requests.request.call_args
		self.assertEqual(call.args[0], "POST")
		self.assertTrue(call.args[1].endswith("/waba_1/flows"))
		self.assertEqual(
			call.kwargs["json"],
			{"name": "Lead form", "categories": ["LEAD_GENERATION"], "clone_flow_id": "7001"},
		)

	def test_a_flow_is_deleted_by_its_id(self):
		with patch(REQUESTS) as requests:
			requests.request.return_value = response({"success": True})

			self.client.delete_flow("7001")

		call = requests.request.call_args
		self.assertEqual(call.args[0], "DELETE")
		self.assertTrue(call.args[1].endswith("/7001"))
