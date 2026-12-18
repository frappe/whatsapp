# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import mimetypes
from pathlib import PurePosixPath

import frappe
from frappe import _
from frappe.core.api.file import get_max_file_size
from frappe.utils import add_days, cint, now_datetime

from whatsapp.whatsapp.api.utils import log
from whatsapp.whatsapp.doctype.wa_message.wa_message import WAMessage, _get_whatsapp_client

MEDIA_TYPES = ("image", "audio", "document", "video", "sticker")
# Meta deletes the media of an incoming message after this.
META_KEEPS_MEDIA_DAYS = 7


def enqueue_download(message: str) -> None:
	frappe.enqueue(download_incoming_media, queue="long", message=message, enqueue_after_commit=True)


def retry_missing_media() -> None:
	"""Daily: a download that failed, or media from before this app downloaded any."""
	for message in frappe.get_all(
		"WA Message",
		filters={
			"direction": "Incoming",
			"media_id": ["is", "set"],
			"attach": ["is", "not set"],
			"creation": [">", add_days(now_datetime(), -META_KEEPS_MEDIA_DAYS)],
		},
		pluck="name",
	):
		enqueue_download(message)


def download_incoming_media(message: str) -> None:
	doc = frappe.get_doc("WA Message", message)
	if doc.attach:
		return

	try:
		content = _fetch(doc)
		file = _save_file(doc, content)
	except Exception as e:  # the file comes from a customer, and File parses some formats
		log(
			"Warning",
			"API",
			f"Could not download the media of {doc.name}: {e}",
			account=doc.whatsapp_account,
			reference_doctype="WA Message",
			reference_docname=doc.name,
			traceback=frappe.get_traceback(),
		)
		return

	doc.db_set({"attach": file.file_url, "media_url": file.file_url}, update_modified=False)
	doc.notify_change()


def _fetch(doc: WAMessage) -> bytes:
	account = frappe.get_doc("WA Account", doc.whatsapp_account)
	client = _get_whatsapp_client(account, frappe.get_single("WA Settings"))
	media = client.get_media(doc.media_id)
	if cint(media.get("file_size")) > get_max_file_size():
		frappe.throw(_("The file is larger than this site allows"))
	return client.download_media(media["url"])


def _save_file(doc: WAMessage, content: bytes):
	return frappe.get_doc(
		doctype="File",
		file_name=_file_name(doc),
		attached_to_doctype="WA Message",
		attached_to_name=doc.name,
		attached_to_field="attach",
		is_private=1,
		content=content,
	).insert(ignore_permissions=True)


def _file_name(doc: WAMessage) -> str:
	"""Until the download, `media_url` holds the name the customer gave a document."""
	if given := PurePosixPath(doc.media_url or "").name:
		return given
	extension = mimetypes.guess_extension((doc.mime_type or "").split(";")[0]) or ""
	return f"whatsapp-{doc.name}{extension}"
