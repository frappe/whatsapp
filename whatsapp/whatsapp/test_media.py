# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and Contributors
# See license.txt

from unittest.mock import patch

import frappe
import requests
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime

from whatsapp.whatsapp.media import download_incoming_media, retry_missing_media
from whatsapp.whatsapp.webhook import _create_incoming_message

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
CDN_URL = "https://lookaside.fbsbx.com/whatsapp_business/attachments/?mid=1"


class FakeMeta:
	"""Answers the media lookup, then the download, and keeps the requests it got."""

	def __init__(self, content: bytes = PNG, file_size: int | None = None, url: str = CDN_URL):
		self.content, self.file_size, self.url = content, file_size or len(content), url
		self.requests = []

	def __call__(self, method: str, url: str, **kwargs) -> requests.Response:
		self.requests.append((url, kwargs))
		response = requests.Response()
		response.status_code = 200
		if url == self.url:
			response._content = self.content
		else:
			response._content = frappe.as_json({"url": self.url, "file_size": self.file_size}).encode()
		return response


class TestIncomingMedia(IntegrationTestCase):
	def setUp(self):
		uid = frappe.generate_hash(length=8)
		self.account = (
			frappe.get_doc(
				doctype="WA Account",
				app="whatsapp",
				account_name=f"_Test Media {uid}",
				phone_id=f"phone_{uid}",
				business_id="test_biz",
				access_token="test_token",
			)
			.insert()
			.name
		)
		self.enterContext(
			patch("whatsapp.whatsapp.api.outbound_url.resolve", return_value=["157.240.1.1"]),
		)

	def _receive(self, msg_type: str = "image", **media) -> str:
		message_id = f"wamid.{frappe.generate_hash(length=10)}"
		media = {"id": f"media_{message_id}", "mime_type": "image/png", **media}
		with patch("whatsapp.whatsapp.webhook.enqueue_download") as self.enqueue:
			_create_incoming_message(
				{"from": "919876543210", "id": message_id, "type": msg_type, msg_type: media}, self.account
			)
		return frappe.db.get_value("WA Message", {"message_id": message_id})

	def _download(self, name: str, meta: FakeMeta | None = None) -> FakeMeta:
		meta = meta or FakeMeta()
		with patch("whatsapp.whatsapp.api.whatsapp.send", side_effect=meta):
			download_incoming_media(name)
		return meta

	def _file(self, name: str):
		return frappe.get_doc("File", {"attached_to_doctype": "WA Message", "attached_to_name": name})

	def _has_file(self, name: str) -> bool:
		return bool(frappe.db.exists("File", {"attached_to_doctype": "WA Message", "attached_to_name": name}))

	def test_webhook_keeps_the_caption_and_queues_the_download(self):
		name = self._receive(caption="Here is the broken part")

		self.assertEqual(frappe.db.get_value("WA Message", name, "message"), "Here is the broken part")
		self.enqueue.assert_called_once_with(name)

	def test_text_message_queues_no_download(self):
		with patch("whatsapp.whatsapp.webhook.enqueue_download") as enqueue:
			_create_incoming_message(
				{
					"from": "919876543210",
					"id": f"wamid.{frappe.generate_hash(length=10)}",
					"type": "text",
					"text": {"body": "Hi"},
				},
				self.account,
			)

		enqueue.assert_not_called()

	def test_file_is_private_and_attached_to_the_message(self):
		name = self._receive()
		meta = self._download(name)

		file = self._file(name)
		self.assertTrue(file.is_private)
		self.assertEqual(file.get_content(encodings=[]), PNG)
		message = frappe.get_doc("WA Message", name)
		self.assertEqual((message.media_url, message.attach), (file.file_url, file.file_url))
		self.assertEqual(meta.requests[1][1]["headers"], {"Authorization": "Bearer test_token"})

	def test_document_keeps_the_name_the_customer_gave_it(self):
		name = self._receive("document", filename="../quote 12.csv", mime_type="text/csv")
		self._download(name, FakeMeta(content=frappe.generate_hash().encode()))

		self.assertEqual(self._file(name).file_name, "quote 12.csv")

	def test_voice_note_gets_an_extension_from_its_mime_type(self):
		name = self._receive("audio", mime_type="audio/ogg; codecs=opus")
		self._download(name, FakeMeta(content=frappe.generate_hash().encode()))

		self.assertTrue(self._file(name).file_name.endswith(".ogg"))

	def test_downloading_twice_keeps_one_file(self):
		name = self._receive()
		self._download(name)
		second = self._download(name)

		self.assertEqual(second.requests, [])
		self.assertEqual(
			frappe.db.count("File", {"attached_to_doctype": "WA Message", "attached_to_name": name}), 1
		)

	def test_file_over_the_site_limit_is_not_downloaded(self):
		name = self._receive()
		with patch("whatsapp.whatsapp.media.get_max_file_size", return_value=10):
			meta = self._download(name, FakeMeta(file_size=11))

		self.assertEqual(len(meta.requests), 1)
		self.assertFalse(self._has_file(name))
		self.assertTrue(frappe.db.exists("WA Log", {"reference_docname": name, "level": "Warning"}))

	def test_access_token_is_not_sent_to_a_private_host(self):
		name = self._receive()
		with patch("whatsapp.whatsapp.api.outbound_url.resolve", return_value=["10.0.0.1"]):
			meta = self._download(name)

		self.assertEqual(len(meta.requests), 1)
		self.assertFalse(self._has_file(name))

	def test_failed_download_is_logged_and_leaves_the_message(self):
		name = self._receive()
		with patch("whatsapp.whatsapp.api.whatsapp.send", side_effect=requests.ConnectionError("down")):
			download_incoming_media(name)

		self.assertFalse(frappe.db.get_value("WA Message", name, "attach"))
		self.assertTrue(frappe.db.exists("WA Log", {"reference_docname": name, "level": "Warning"}))

	def test_damaged_file_is_logged_and_leaves_the_message(self):
		name = self._receive("document", filename="bill.pdf", mime_type="application/pdf")
		self._download(name, FakeMeta(content=b"%PDF-1.4 cut off"))

		self.assertFalse(self._has_file(name))
		self.assertTrue(frappe.db.exists("WA Log", {"reference_docname": name, "level": "Warning"}))

	def test_open_chat_is_told_when_the_file_arrives(self):
		name = self._receive()
		with patch(
			"whatsapp.whatsapp.doctype.wa_message.wa_message.WAMessage.notify_change"
		) as notify_change:
			self._download(name)

		notify_change.assert_called_once()

	def test_retry_covers_what_meta_still_keeps(self):
		missing, downloaded, expired = self._receive(), self._receive(), self._receive()
		self._download(downloaded)
		frappe.db.set_value("WA Message", expired, "creation", add_days(now_datetime(), -8))

		with patch("whatsapp.whatsapp.media.enqueue_download") as enqueue:
			retry_missing_media()

		retried = {call.args[0] for call in enqueue.call_args_list}
		self.assertIn(missing, retried)
		self.assertFalse({downloaded, expired} & retried)
