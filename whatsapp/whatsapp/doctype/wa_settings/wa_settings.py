# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

from frappe import _
from frappe.model.document import Document

from whatsapp.whatsapp.api.outbound_url import validate_outbound_url


class WASettings(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		webhook_secret: DF.Password | None
		webhook_verify_token: DF.Data | None
		whatsapp_api_url: DF.Data | None
		whatsapp_api_version: DF.Data | None
	# end: auto-generated types

	def validate(self):
		# Every call to Meta sends an account's access token to this URL.
		if self.whatsapp_api_url and self.has_value_changed("whatsapp_api_url"):
			validate_outbound_url(self.whatsapp_api_url, _(self.meta.get_label("whatsapp_api_url")))
