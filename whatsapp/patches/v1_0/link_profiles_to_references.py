import frappe

from whatsapp.whatsapp.doctype.wa_profile.wa_profile import link_profile


def execute():
	"""Link each conversation to the records its messages were filed under, so a record still
	shows its chat now that chats are read through profile links."""
	pairs = frappe.get_all(
		"WA Message",
		filters={"reference_doctype": ("is", "set"), "reference_docname": ("is", "set")},
		fields=["to", "reference_doctype", "reference_docname"],
		distinct=True,
	)
	for pair in pairs:
		if _exists(pair.reference_doctype, pair.reference_docname) and frappe.db.exists(
			"WA Profile", pair.to
		):
			link_profile(pair.to, pair.reference_doctype, pair.reference_docname)


def _exists(doctype: str, docname: str) -> bool:
	return bool(frappe.db.exists("DocType", doctype) and frappe.db.exists(doctype, docname))
