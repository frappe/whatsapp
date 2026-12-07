import frappe
from frappe.tests import IntegrationTestCase

from whatsapp.patches.v1_0.link_profiles_to_references import execute
from whatsapp.patches.v1_0.test_inactive_to_disabled import make_account


class IntegrationTestLinkProfilesToReferences(IntegrationTestCase):
	def test_each_referenced_record_is_linked_to_the_conversation_once(self):
		account = make_account("_Test Link Profiles")
		profile = frappe.get_doc(
			doctype="WA Profile", phone_number="+14155550199", whatsapp_account=account
		).insert()
		first = frappe.get_doc(doctype="ToDo", description="first").insert().name
		second = frappe.get_doc(doctype="ToDo", description="second").insert().name
		for docname in (first, first, second, "_Test Deleted ToDo"):
			stored_message(profile.name, account, "ToDo", docname)
		stored_message(profile.name, account, None, None)

		execute()
		execute()

		links = frappe.get_all(
			"Dynamic Link",
			filters={"parenttype": "WA Profile", "parent": profile.name},
			fields=["link_doctype", "link_name"],
			order_by="link_name asc",
		)
		self.assertEqual(
			sorted((link.link_doctype, link.link_name) for link in links),
			sorted([("ToDo", first), ("ToDo", second)]),
		)


def stored_message(profile: str, account: str, reference_doctype: str | None, reference_docname: str | None):
	"""A message as it sat in the database, filed by reference before conversations were linked."""
	message = frappe.get_doc(
		doctype="WA Message",
		direction="Incoming",
		to=profile,
		whatsapp_account=account,
		message="hello",
	).insert(ignore_permissions=True)
	frappe.db.set_value(
		"WA Message",
		message.name,
		{"reference_doctype": reference_doctype, "reference_docname": reference_docname},
		update_modified=False,
	)
