import frappe
from frappe.query_builder.functions import Count

from whatsapp.whatsapp.api.utils import log


def execute():
	"""Make `phone_id` unique before model sync adds its unique index, which would fail on
	any repeated value, blanks included."""
	frappe.db.set_value("WA Account", {"phone_id": ""}, "phone_id", None, update_modified=False)

	Account = frappe.qb.DocType("WA Account")
	shared = (
		frappe.qb.from_(Account)
		.select(Account.phone_id)
		.where(Account.phone_id.isnotnull())
		.groupby(Account.phone_id)
		.having(Count("*") > 1)
	).run(pluck=True)

	for phone_id in shared:
		keep, *others = frappe.get_all(
			"WA Account", filters={"phone_id": phone_id}, pluck="name", order_by="creation asc, name asc"
		)
		for name in others:
			frappe.db.set_value("WA Account", name, {"phone_id": None, "disabled": 1}, update_modified=False)
			log(
				"Warning",
				"System",
				f"Disabled {name}: {keep} has the same phone number ID. Set this account's own "
				"phone number ID before enabling it.",
				account=name,
			)
