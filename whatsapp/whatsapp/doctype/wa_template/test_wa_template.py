# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and Contributors
# See license.txt

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from whatsapp.patches.v1_0.fix_invalid_language_codes import execute as fix_invalid_language_codes
from whatsapp.whatsapp.api.test_messages import WithoutHostAccessGuards
from whatsapp.whatsapp.doctype.wa_account.test_wa_account import drop_permission_cache, make_user_with_rights
from whatsapp.whatsapp.doctype.wa_template.wa_template import (
	_ensure_language,
	_mark_deleted_templates,
	_upsert_template,
	create_template_and_push,
	get_active_accounts,
	get_doctype_columns,
	get_sendable_templates,
	get_variable_fields,
)

EXTRA_TEST_RECORD_DEPENDENCIES = []
IGNORE_TEST_RECORD_DEPENDENCIES = ["WA Account", "WA Language"]


class IntegrationTestWATemplate(WithoutHostAccessGuards, IntegrationTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		_ensure_language("en_US")

	def _make_account(self) -> str:
		uid = frappe.generate_hash(length=6)
		doc = frappe.get_doc(
			doctype="WA Account",
			app="whatsapp",
			account_name=f"_Test Account {uid}",
			status="Active",
			phone_id=f"phone_{uid}",
			business_id="test_business",
			app_id="test_app",
			access_token="test_token",
		).insert()
		return doc.name

	def test_sync_preserves_local_variable_field(self):
		"""Hourly sync from Meta must not clobber user-configured variable_field mappings."""
		from whatsapp.whatsapp.doctype.wa_template.wa_template import _upsert_template

		account = self._make_account()
		uid = frappe.generate_hash(length=6)
		template_name = f"_test_var_field_{uid}"

		doc = frappe.get_doc(
			doctype="WA Template",
			template_label=template_name,
			template_name=template_name,
			template_type="Utility",
			language="en_US",
			message="Hello {{name}}, order {{order_id}}",
			whatsapp_account=account,
			whatsapp_template_id=uid,
			status="Pending",
			variable_format="Named",
			reference_doctype="User",
			template_variables=[
				{"variable_name": "name", "variable_example": "John", "variable_field": "full_name"},
				{"variable_name": "order_id", "variable_example": "123", "variable_field": "email"},
			],
		).insert()

		meta_payload = {
			"id": uid,
			"name": template_name,
			"category": "UTILITY",
			"language": "en_US",
			"status": "APPROVED",
			"components": [
				{
					"type": "BODY",
					"text": "Hello {{name}}, order {{order_id}}",
					"example": {
						"body_text_named_params": [
							{"param_name": "name", "example": "John"},
							{"param_name": "order_id", "example": "123"},
						]
					},
				}
			],
		}
		_upsert_template(meta_payload, account)

		doc.reload()
		self.assertEqual(doc.status, "Approved")
		fields_by_name = {v.variable_name: v.variable_field for v in doc.template_variables}
		self.assertEqual(fields_by_name["name"], "full_name")
		self.assertEqual(fields_by_name["order_id"], "email")

	@patch("whatsapp.whatsapp.doctype.wa_template.wa_template.WhatsApp")
	def test_push_to_meta_logs_without_link_validation_error_on_new_doc(self, MockWhatsApp):
		"""_push_to_meta runs in before_save (doc not yet in DB). Log writes must not
		fail with LinkValidationError trying to validate WhatsApp Template: <name>."""
		MockWhatsApp.return_value.create_template.return_value = {
			"id": "tmpl_123",
			"status": "PENDING",
		}

		account = self._make_account()
		uid = frappe.generate_hash(length=6)
		template_label = f"_Test Push {uid}"

		doc = frappe.get_doc(
			doctype="WA Template",
			template_label=template_label,
			template_name=f"_test_push_{uid}",
			template_type="Utility",
			language="en_US",
			message="Hello world",
			whatsapp_account=account,
		).insert()

		self.assertEqual(doc.whatsapp_template_id, "tmpl_123")
		self.assertEqual(doc.status, "Pending")

		log_exists = frappe.db.exists(
			"WA Log",
			{
				"event_type": "Template",
				"message": ["like", f"%{template_label}%pushed to Meta%"],
			},
		)
		self.assertTrue(log_exists, "expected a success WhatsApp Log row for the template push")

	@patch("whatsapp.whatsapp.doctype.wa_template.wa_template.WhatsApp")
	def test_image_template_uploads_sample_before_create(self, MockWhatsApp):
		"""A media header is uploaded with the resumable API before Meta creates the template."""
		MockWhatsApp.return_value.upload_template_sample.return_value = "4::sample"
		MockWhatsApp.return_value.create_template.return_value = {
			"id": "tmpl_img",
			"status": "PENDING",
		}
		account = self._make_account()
		uid = frappe.generate_hash(length=6)
		sample = frappe.get_doc(
			doctype="File",
			file_name=f"sample_{uid}.png",
			is_private=0,
			content=b"png-bytes",
		).insert(ignore_permissions=True)

		doc = frappe.get_doc(
			doctype="WA Template",
			template_label=f"_Test Image {uid}",
			template_name=f"_test_image_{uid}",
			template_type="Marketing",
			language="en_US",
			message="See the picture",
			header_type="Image",
			header_media=sample.file_url,
			whatsapp_account=account,
		).insert()

		self.assertEqual(doc.header_media_handle, "4::sample")
		MockWhatsApp.return_value.upload_template_sample.assert_called_once()
		payload = MockWhatsApp.return_value.create_template.call_args.args[0]
		header = next(row for row in payload["components"] if row["type"] == "HEADER")
		self.assertEqual(header["example"]["header_handle"], ["4::sample"])

	@patch("whatsapp.whatsapp.doctype.wa_template.wa_template.WhatsApp")
	def test_repush_of_a_local_template_does_not_update_in_meta(self, MockWhatsApp):
		"""The save right after a re-push carries a freshly assigned id; Meta refuses an edit of
		a pending template, so that save must not try one."""
		MockWhatsApp.return_value.create_template.return_value = {"id": "tmpl_456", "status": "PENDING"}
		account = self._make_account()
		uid = frappe.generate_hash(length=6)
		local = frappe.get_doc(
			doctype="WA Template",
			template_label=f"_Test Repush {uid}",
			template_name=f"_test_repush_{uid}",
			template_type="Utility",
			language="en_US",
			message="Hello again",
			whatsapp_account=account,
		)
		local.flags.from_sync = True
		local.insert()

		create_template_and_push({"name": local.name, "__islocal": False}, account)

		doc = frappe.get_doc("WA Template", local.name)
		self.assertEqual(doc.whatsapp_template_id, "tmpl_456")
		self.assertEqual(doc.status, "Pending")
		MockWhatsApp.return_value.update_template.assert_not_called()

	@patch("whatsapp.whatsapp.doctype.wa_template.wa_template.WhatsApp")
	def test_variable_without_example_is_refused_before_meta(self, MockWhatsApp):
		uid = frappe.generate_hash(length=6)
		doc = frappe.get_doc(
			doctype="WA Template",
			template_label=f"_Test Example {uid}",
			template_type="Utility",
			language="en_US",
			message="Hi {{customer_name}}",
			whatsapp_account=self._make_account(),
			template_variables=[{"variable_name": "customer_name", "variable_example": " "}],
		)

		with self.assertRaisesRegex(frappe.ValidationError, "customer_name"):
			doc.insert()
		MockWhatsApp.return_value.create_template.assert_not_called()

		doc.template_variables[0].variable_example = "Asha"
		MockWhatsApp.return_value.create_template.return_value = {"id": f"tmpl_{uid}", "status": "PENDING"}
		doc.insert()
		self.assertEqual(doc.status, "Pending")

	def test_empty_text_header_is_left_out_of_the_payload(self):
		from whatsapp.whatsapp.api.utils import build_create_template_payload

		doc = frappe.new_doc("WA Template", template_label="No header", message="Hello")
		self.assertEqual(doc.header_type, "Text")
		self.assertEqual([c["type"] for c in build_create_template_payload(doc)["components"]], ["BODY"])

		doc.header_text = "Order update"
		self.assertEqual(build_create_template_payload(doc)["components"][0]["text"], "Order update")

	def test_active_accounts_leave_out_disabled_ones(self):
		active = self._make_account()
		disabled = frappe.get_doc("WA Account", self._make_account()).update({"disabled": 1}).save().name

		names = [account["name"] for account in get_active_accounts()]
		self.assertIn(active, names)
		self.assertNotIn(disabled, names)

	def test_template_without_label_asks_for_it(self):
		doc = frappe.get_doc(
			doctype="WA Template",
			template_type="Utility",
			language="en_US",
			message="Hello",
			whatsapp_account=self._make_account(),
		)
		with self.assertRaisesRegex(frappe.MandatoryError, "Template label"):
			doc.insert()

	def test_sync_leaves_variable_field_empty_for_new_variables(self):
		"""New variables introduced by Meta should start with empty variable_field."""
		from whatsapp.whatsapp.doctype.wa_template.wa_template import _upsert_template

		account = self._make_account()
		uid = frappe.generate_hash(length=6)
		template_name = f"_test_new_var_{uid}"

		frappe.get_doc(
			doctype="WA Template",
			template_label=template_name,
			template_name=template_name,
			template_type="Utility",
			language="en_US",
			message="Hello {{name}}",
			whatsapp_account=account,
			whatsapp_template_id=uid,
			status="Pending",
			variable_format="Named",
			template_variables=[
				{"variable_name": "name", "variable_example": "John", "variable_field": "full_name"},
			],
		).insert()

		meta_payload = {
			"id": uid,
			"name": template_name,
			"category": "UTILITY",
			"language": "en_US",
			"status": "APPROVED",
			"components": [
				{
					"type": "BODY",
					"text": "Hello {{name}}, your code is {{otp}}",
					"example": {
						"body_text_named_params": [
							{"param_name": "name", "example": "John"},
							{"param_name": "otp", "example": "9999"},
						]
					},
				}
			],
		}
		_upsert_template(meta_payload, account)

		doc = frappe.get_doc("WA Template", {"template_name": template_name})
		fields_by_name = {v.variable_name: v.variable_field for v in doc.template_variables}
		self.assertEqual(fields_by_name["name"], "full_name")
		self.assertEqual(fields_by_name.get("otp", ""), "")

	def test_sync_keeps_the_long_media_link_of_a_header(self):
		"""Meta gives the sample of a media header as a signed link, longer than a Data field holds."""
		account = self._make_account()
		uid = frappe.generate_hash(length=6)
		link = f"https://scontent.whatsapp.net/v/sample.jpg?oh={'a' * 300}"
		meta_payload = {
			"id": uid,
			"name": f"_test_media_link_{uid}",
			"category": "MARKETING",
			"language": "en_US",
			"status": "APPROVED",
			"components": [
				{"type": "HEADER", "format": "IMAGE", "example": {"header_handle": [link]}},
				{"type": "BODY", "text": "See the picture"},
			],
		}
		_upsert_template(meta_payload, account)

		self.assertEqual(
			frappe.db.get_value("WA Template", {"whatsapp_template_id": uid}, "header_media_handle"), link
		)


class IntegrationTestCreateTemplatePermission(WithoutHostAccessGuards, IntegrationTestCase):
	"""Meta keeps a pushed template, so the permission check comes before the push."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.addClassCleanup(drop_permission_cache, "WA Template", "WA Account")
		_ensure_language("en_US")
		uid = frappe.generate_hash(length=6)
		cls.account = (
			frappe.get_doc(
				doctype="WA Account",
				app="whatsapp",
				account_name=f"_Test Push Account {uid}",
				status="Active",
				phone_id=f"phone_{uid}",
				business_id="test_business",
				access_token="test_token",
			)
			.insert()
			.name
		)
		cls.reader = make_user_with_rights({"WA Template": ("read",), "WA Account": ("read",)})
		cls.author_without_account = make_user_with_rights({"WA Template": ("read", "write", "create")})
		cls.account_reader = make_user_with_rights({"WA Account": ("read",)})

	def tearDown(self):
		frappe.set_user("Administrator")

	def _template_data(self) -> dict:
		uid = frappe.generate_hash(length=6)
		return {
			"template_label": f"_Test Push {uid}",
			"template_name": f"_test_push_{uid}",
			"template_type": "Utility",
			"language": "en_US",
			"message": "Hello",
		}

	@patch("whatsapp.whatsapp.doctype.wa_template.wa_template.WhatsApp")
	def test_a_user_who_cannot_create_templates_sends_nothing_to_meta(self, MockWhatsApp):
		frappe.set_user(self.reader)

		with self.assertRaises(frappe.PermissionError):
			create_template_and_push(self._template_data(), self.account)

		MockWhatsApp.return_value.create_template.assert_not_called()

	@patch("whatsapp.whatsapp.doctype.wa_template.wa_template.WhatsApp")
	def test_a_user_who_cannot_edit_a_template_sends_nothing_to_meta(self, MockWhatsApp):
		local = frappe.get_doc(doctype="WA Template", whatsapp_account=self.account, **self._template_data())
		local.flags.from_sync = True
		local.insert()
		frappe.set_user(self.reader)

		with self.assertRaises(frappe.PermissionError):
			create_template_and_push({"name": local.name, "__islocal": False}, self.account)

		MockWhatsApp.return_value.create_template.assert_not_called()

	def test_editing_a_template_on_meta_checks_write_permission_first(self):
		local = frappe.get_doc(
			doctype="WA Template",
			whatsapp_account=self.account,
			whatsapp_template_id="tmpl_on_meta",
			**self._template_data(),
		)
		local.flags.from_sync = True
		local.insert()
		frappe.set_user(self.account_reader)

		with self.assertRaises(frappe.PermissionError) as ctx:
			create_template_and_push({"name": local.name, "__islocal": False}, self.account)

		self.assertNotIn("tmpl_on_meta", str(ctx.exception))

	@patch("whatsapp.whatsapp.doctype.wa_template.wa_template.WhatsApp")
	def test_a_user_who_cannot_read_the_account_sends_nothing_to_meta(self, MockWhatsApp):
		frappe.set_user(self.author_without_account)

		with self.assertRaises(frappe.PermissionError):
			create_template_and_push(self._template_data(), self.account)

		MockWhatsApp.return_value.create_template.assert_not_called()

	@patch("whatsapp.whatsapp.doctype.wa_template.wa_template.WhatsApp")
	def test_a_user_who_can_create_templates_pushes_one(self, MockWhatsApp):
		MockWhatsApp.return_value.create_template.return_value = {"id": "tmpl_789", "status": "PENDING"}

		result = create_template_and_push(self._template_data(), self.account)

		self.assertEqual(result["whatsapp_template_id"], "tmpl_789")


class IntegrationTestTemplateLanguages(IntegrationTestCase):
	"""Meta scopes a template as (name, language), so variants are separate records here."""

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		_ensure_language("en_US")
		self.account = self._make_account()
		self.uid = frappe.generate_hash(length=6)
		self.template_name = f"_test_lang_{self.uid}"

	def _make_account(self) -> str:
		uid = frappe.generate_hash(length=6)
		return (
			frappe.get_doc(
				doctype="WA Account",
				app="whatsapp",
				account_name=f"_Test Lang Acc {uid}",
				status="Active",
				phone_id=f"phone_{uid}",
				business_id="test_business",
				app_id="test_app",
				access_token="test_token",
			)
			.insert()
			.name
		)

	def _meta_payload(self, language: str, body: str, meta_id: str = "") -> dict:
		return {
			"id": meta_id or f"{self.uid}_{language}",
			"name": self.template_name,
			"category": "UTILITY",
			"language": language,
			"status": "APPROVED",
			"components": [{"type": "BODY", "text": body}],
		}

	def test_variants_of_one_name_become_separate_records(self):
		_upsert_template(self._meta_payload("en_US", "Hello"), self.account)
		_upsert_template(self._meta_payload("pt_BR", "Ola"), self.account)

		variants = frappe.get_all(
			"WA Template",
			filters={"template_name": self.template_name, "whatsapp_account": self.account},
			fields=["language", "message", "whatsapp_template_id"],
		)
		by_language = {v.language: v for v in variants}
		self.assertEqual(set(by_language), {"en_US", "pt_BR"})
		self.assertEqual(by_language["en_US"].message, "Hello")
		self.assertEqual(by_language["pt_BR"].message, "Ola")
		self.assertNotEqual(
			by_language["en_US"].whatsapp_template_id, by_language["pt_BR"].whatsapp_template_id
		)

	def test_unknown_language_code_is_created_rather_than_rejected(self):
		unknown_code = f"xx_{frappe.generate_hash(length=4).upper()}"
		self.addCleanup(frappe.delete_doc, "WA Language", unknown_code, force=True)

		_upsert_template(self._meta_payload(unknown_code, "Hello"), self.account)

		self.assertTrue(frappe.db.exists("WA Language", unknown_code))
		self.assertEqual(frappe.db.get_value("WA Language", unknown_code, "language_name"), unknown_code)

	def test_language_insert_survives_a_racing_sync(self):
		"""Two accounts syncing at once can both clear the check, so the loser must not raise."""
		code = f"xx_{frappe.generate_hash(length=4).upper()}"
		self.addCleanup(frappe.delete_doc, "WA Language", code, force=True)
		_ensure_language(code)

		real_exists = frappe.db.exists

		def language_looks_missing(*args, **kwargs):
			if args[:2] == ("WA Language", code):
				return None
			return real_exists(*args, **kwargs)

		with patch.object(frappe.db, "exists", side_effect=language_looks_missing):
			_ensure_language(code)

		self.assertTrue(real_exists("WA Language", code))

	def test_removing_one_variant_leaves_its_siblings_alone(self):
		_upsert_template(self._meta_payload("en_US", "Hello"), self.account)
		_upsert_template(self._meta_payload("pt_BR", "Ola"), self.account)

		_mark_deleted_templates({(self.template_name, "en_US")}, self.account)

		statuses = dict(
			frappe.get_all(
				"WA Template",
				filters={"template_name": self.template_name, "whatsapp_account": self.account},
				fields=["language", "status"],
				as_list=True,
			)
		)
		self.assertEqual(statuses["en_US"], "Approved")
		self.assertEqual(statuses["pt_BR"], "Deleted")

	def test_same_name_and_language_can_exist_in_two_accounts(self):
		other_account = self._make_account()

		_upsert_template(self._meta_payload("en_US", "Hello", "meta_a"), self.account)
		_upsert_template(self._meta_payload("en_US", "Hello", "meta_b"), other_account)

		accounts = frappe.get_all(
			"WA Template",
			filters={"template_name": self.template_name, "language": "en_US"},
			pluck="whatsapp_account",
		)
		self.assertCountEqual(accounts, [self.account, other_account])

	def test_sync_does_not_delete_another_accounts_templates(self):
		other_account = self._make_account()
		_upsert_template(self._meta_payload("en_US", "Hello"), other_account)

		_mark_deleted_templates(set(), self.account)

		status = frappe.db.get_value(
			"WA Template",
			{"template_name": self.template_name, "whatsapp_account": other_account},
			"status",
		)
		self.assertEqual(status, "Approved")

	def _synced_label(self) -> str:
		return frappe.db.get_value(
			"WA Template",
			{"template_name": self.template_name, "whatsapp_account": self.account},
			"template_label",
		)

	def test_a_synced_template_gets_a_readable_label(self):
		self.template_name = f"order__shipped_{self.uid.lower()}"

		_upsert_template(self._meta_payload("en_US", "Hello"), self.account)

		self.assertEqual(self._synced_label(), f"Order shipped {self.uid.lower()}")

	def test_sync_makes_a_raw_name_label_readable(self):
		self.template_name = f"order_shipped_{self.uid.lower()}"
		_upsert_template(self._meta_payload("en_US", "Hello"), self.account)
		frappe.db.set_value(
			"WA Template", {"template_name": self.template_name}, "template_label", self.template_name
		)

		_upsert_template(self._meta_payload("en_US", "Hello"), self.account)

		self.assertEqual(self._synced_label(), f"Order shipped {self.uid.lower()}")

	def test_sync_keeps_a_label_someone_chose(self):
		self.template_name = f"order_shipped_{self.uid.lower()}"
		_upsert_template(self._meta_payload("en_US", "Hello"), self.account)
		frappe.db.set_value(
			"WA Template", {"template_name": self.template_name}, "template_label", "Shipping update"
		)

		_upsert_template(self._meta_payload("en_US", "Hello"), self.account)

		self.assertEqual(self._synced_label(), "Shipping update")


class IntegrationTestGetSendableTemplates(WithoutHostAccessGuards, IntegrationTestCase):
	"""Sendable means bound to the DocType, or unbound with no variables to resolve."""

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		_ensure_language("en_US")
		self.account = self._make_account()
		self.uid = frappe.generate_hash(length=6)

	def _make_account(self) -> str:
		uid = frappe.generate_hash(length=6)
		return (
			frappe.get_doc(
				doctype="WA Account",
				app="whatsapp",
				account_name=f"_Test Sendable Acc {uid}",
				status="Active",
				phone_id=f"phone_{uid}",
				business_id="test_business",
				app_id="test_app",
				access_token="test_token",
			)
			.insert()
			.name
		)

	def _make_template(
		self,
		suffix: str,
		*,
		status: str = "Approved",
		reference_doctype: str = "",
		message: str = "Hello there",
		template_variables: list | None = None,
		buttons: list | None = None,
	) -> str:
		name = f"_test_sendable_{suffix}_{self.uid}"
		return (
			frappe.get_doc(
				doctype="WA Template",
				template_label=name,
				template_name=name,
				template_type="Utility",
				language="en_US",
				message=message,
				whatsapp_account=self.account,
				# A template id short-circuits the push to Meta on insert.
				whatsapp_template_id=f"{suffix}_{self.uid}",
				status=status,
				variable_format="Named",
				reference_doctype=reference_doctype,
				template_variables=template_variables or [],
				buttons=buttons or [],
			)
			.insert()
			.name
		)

	def test_only_approved_templates_are_returned(self):
		approved = self._make_template("approved", status="Approved", reference_doctype="ToDo")
		pending = self._make_template("pending", status="Pending", reference_doctype="ToDo")
		rejected = self._make_template("rejected", status="Rejected", reference_doctype="ToDo")

		names = [t.name for t in get_sendable_templates("ToDo")]
		self.assertIn(approved, names)
		self.assertNotIn(pending, names)
		self.assertNotIn(rejected, names)

	def test_templates_bound_to_another_doctype_are_excluded(self):
		other = self._make_template("otherdoctype", reference_doctype="Contact")
		self.assertNotIn(other, [t.name for t in get_sendable_templates("ToDo")])

	def test_language_and_template_name_are_returned(self):
		"""The picker shows a language badge, and one name per language looks identical without it."""
		approved = self._make_template("with_language", reference_doctype="ToDo")

		row = next(t for t in get_sendable_templates("ToDo") if t.name == approved)
		self.assertEqual(row["language"], "en_US")
		self.assertEqual(row["template_name"], f"_test_sendable_with_language_{self.uid}")
		self.assertEqual(row["template_label"], f"_test_sendable_with_language_{self.uid}")

	def test_unbound_template_without_variables_is_included(self):
		unbound = self._make_template("unbound_clean", reference_doctype="", message="No vars here")
		self.assertIn(unbound, [t.name for t in get_sendable_templates("ToDo")])

	def test_unbound_template_with_variables_is_excluded(self):
		"""Nothing can resolve its variables, so it must never reach the picker."""
		unbound = self._make_template(
			"unbound_vars",
			reference_doctype="",
			message="Hi {{first_name}}",
			template_variables=[
				{"variable_name": "first_name", "variable_example": "John", "variable_field": ""}
			],
		)
		self.assertNotIn(unbound, [t.name for t in get_sendable_templates("ToDo")])

	def test_bound_template_with_variables_is_included(self):
		bound = self._make_template(
			"bound_vars",
			reference_doctype="ToDo",
			message="Hi {{description}}",
			template_variables=[
				{
					"variable_name": "description",
					"variable_example": "Call back",
					"variable_field": "description",
				}
			],
		)
		row = next(t for t in get_sendable_templates("ToDo") if t.name == bound)
		self.assertEqual(
			row["template_variables"],
			[{"variable_name": "description", "variable_field": "description"}],
		)

	def test_buttons_child_table_is_returned(self):
		"""`frappe.get_all` on the parent cannot return a child table; it needs its own query."""
		with_buttons = self._make_template(
			"buttons",
			reference_doctype="ToDo",
			buttons=[
				{"button_type": "URL", "button_text": "Track", "url": "https://example.com"},
				{"button_type": "Phone Number", "button_text": "Call", "phone_number": "+15551230000"},
			],
		)
		template = next(t for t in get_sendable_templates("ToDo") if t.name == with_buttons)

		self.assertEqual(
			[(b["button_type"], b["button_text"]) for b in template["buttons"]],
			[("URL", "Track"), ("Phone Number", "Call")],
		)
		self.assertEqual(template["buttons"][0]["url"], "https://example.com")
		self.assertEqual(template["buttons"][1]["phone_number"], "+15551230000")

	def test_template_without_buttons_gets_an_empty_list(self):
		plain = self._make_template("nobuttons", reference_doctype="ToDo")
		template = next(t for t in get_sendable_templates("ToDo") if t.name == plain)
		self.assertEqual(template["buttons"], [])

	def test_reference_docname_fills_mapped_variables_and_leaves_the_rest(self):
		"""The preview shows what `WA Message` will send: mapped values in, unmapped placeholders kept."""
		todo = frappe.get_doc(doctype="ToDo", description="Call back").insert().name
		bound = self._make_template(
			"filled",
			reference_doctype="ToDo",
			message="Hi {{description}}, your code is {{code}}",
			template_variables=[
				{"variable_name": "description", "variable_example": "x", "variable_field": "description"},
				{"variable_name": "code", "variable_example": "1234", "variable_field": ""},
			],
		)

		row = next(t for t in get_sendable_templates("ToDo", todo) if t.name == bound)
		self.assertEqual(row["message"], "Hi Call back, your code is {{code}}")
		unfilled = next(t for t in get_sendable_templates("ToDo") if t.name == bound)
		self.assertEqual(unfilled["message"], "Hi {{description}}, your code is {{code}}")

	def test_reference_docname_needs_read_permission(self):
		todo = frappe.get_doc(doctype="ToDo", description="Private").insert()
		self._make_template("perm", reference_doctype="ToDo")
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			get_sendable_templates("ToDo", todo.name)

	def test_filters_narrow_the_list_but_cannot_widen_it(self):
		kept = self._make_template("kept", reference_doctype="ToDo")
		dropped = self._make_template("dropped", reference_doctype="ToDo")
		pending = self._make_template("pending_filtered", status="Pending", reference_doctype="ToDo")

		names = [t.name for t in get_sendable_templates("ToDo", filters={"name": ["in", [kept, pending]]})]
		self.assertEqual(names, [kept])
		self.assertNotIn(dropped, names)
		widened = get_sendable_templates("ToDo", filters={"status": "Pending"})
		self.assertNotIn(pending, [t.name for t in widened])

	def test_an_account_lists_only_its_own_templates(self):
		own = self._make_template("own", reference_doctype="ToDo")
		self.account = self._make_account()
		other = self._make_template("other_account", reference_doctype="ToDo")

		names = [t.name for t in get_sendable_templates("ToDo", account=self.account)]
		self.assertIn(other, names)
		self.assertNotIn(own, names)


class TestUtils:
	"""Plain unit tests for utility functions (no DB needed)."""

	def test_get_template_variables_named(self):
		from whatsapp.whatsapp.doctype.wa_template.wa_template import get_template_variables

		result = get_template_variables("Hello {{name}}, your order {{order_id}}")
		assert result == ["name", "order_id"]

	def test_get_template_variables_positional(self):
		from whatsapp.whatsapp.doctype.wa_template.wa_template import get_template_variables

		result = get_template_variables("Hello {{1}}, your order {{2}}")
		assert result == ["1", "2"]

	def test_get_template_variables_empty(self):
		from whatsapp.whatsapp.doctype.wa_template.wa_template import get_template_variables

		assert get_template_variables("") == []
		assert get_template_variables(None) == []

	def test_get_template_variables_spacing(self):
		from whatsapp.whatsapp.doctype.wa_template.wa_template import get_template_variables

		result = get_template_variables("Hello {{ name }}")
		assert result == ["name"]

	def test_resolve_examples_positional_body(self):
		from whatsapp.whatsapp.api.utils import _resolve_examples

		comp = {"type": "BODY", "example": {"body_text": [["John", "123"]]}}
		text = "Hello {{1}}, order {{2}}"
		result = _resolve_examples(text, comp)
		assert result == [("1", "John"), ("2", "123")]

	def test_resolve_examples_positional_header(self):
		from whatsapp.whatsapp.api.utils import _resolve_examples

		comp = {"type": "HEADER", "example": {"header_text": ["Summer Sale"]}}
		text = "Our {{1}} is on!"
		result = _resolve_examples(text, comp)
		assert result == [("1", "Summer Sale")]

	def test_resolve_examples_named_body(self):
		from whatsapp.whatsapp.api.utils import _resolve_examples

		comp = {
			"type": "BODY",
			"example": {
				"body_text_named_params": [
					{"param_name": "name", "example": "John"},
					{"param_name": "order_id", "example": "123"},
				]
			},
		}
		text = "Hello {{name}}, order {{order_id}}"
		result = _resolve_examples(text, comp)
		assert result == [("name", "John"), ("order_id", "123")]

	def test_resolve_examples_named_header(self):
		from whatsapp.whatsapp.api.utils import _resolve_examples

		comp = {
			"type": "HEADER",
			"example": {"header_text_named_params": [{"param_name": "title", "example": "Welcome"}]},
		}
		text = "{{title}}"
		result = _resolve_examples(text, comp)
		assert result == [("title", "Welcome")]

	def test_resolve_examples_no_example(self):
		from whatsapp.whatsapp.api.utils import _resolve_examples

		comp = {"type": "BODY"}
		text = "Hello {{name}}"
		result = _resolve_examples(text, comp)
		assert result == [("name", "name")]

	def test_build_create_payload_named_format(self):
		from whatsapp.whatsapp.api.utils import build_create_template_payload

		doc = _make_mock_doc(
			template_name="test_template",
			language="en_US",
			template_type="Utility",
			message="Hello {{name}}",
			variable_format="Named",
			template_variables_data=[("name", "John")],
		)
		payload = build_create_template_payload(doc)
		assert payload["parameter_format"] == "named"
		body = next(c for c in payload["components"] if c["type"] == "BODY")
		assert "body_text_named_params" in body["example"]
		assert body["example"]["body_text_named_params"] == [{"param_name": "name", "example": "John"}]

	def test_build_create_payload_positional_format(self):
		from whatsapp.whatsapp.api.utils import build_create_template_payload

		doc = _make_mock_doc(
			template_name="test_template",
			language="en_US",
			template_type="Utility",
			message="Hello {{1}}, order {{2}}",
			variable_format="Positional",
			template_variables_data=[("1", "John"), ("2", "123")],
		)
		payload = build_create_template_payload(doc)
		assert "parameter_format" not in payload
		body = next(c for c in payload["components"] if c["type"] == "BODY")
		assert "body_text" in body["example"]
		assert body["example"]["body_text"] == [["John", "123"]]

	def test_build_create_payload_media_header(self):
		from whatsapp.whatsapp.api.utils import build_create_template_payload

		doc = _make_mock_doc(
			template_name="media_test",
			language="en_US",
			template_type="Marketing",
			message="Check this out",
			header_type="Image",
			header_media_handle="4::aW...",
		)
		payload = build_create_template_payload(doc)
		header = next(c for c in payload["components"] if c["type"] == "HEADER")
		assert header["format"] == "IMAGE"
		assert header["example"]["header_handle"] == ["4::aW..."]

	def test_build_create_payload_text_header_named(self):
		from whatsapp.whatsapp.api.utils import build_create_template_payload

		doc = _make_mock_doc(
			template_name="header_test",
			language="en_US",
			template_type="Utility",
			message="Body text",
			header_type="Text",
			header_text="Our {{title}}",
			variable_format="Named",
			template_variables_data=[("title", "Summer Sale")],
		)
		payload = build_create_template_payload(doc)
		header = next(c for c in payload["components"] if c["type"] == "HEADER")
		assert header["format"] == "TEXT"
		assert "header_text_named_params" in header["example"]

	def test_parse_media_header_sync(self):
		from whatsapp.whatsapp.api.utils import parse_whatsapp_template_to_doc

		data = {
			"name": "media_template",
			"category": "MARKETING",
			"language": "en_US",
			"status": "APPROVED",
			"components": [
				{
					"type": "HEADER",
					"format": "IMAGE",
					"example": {"header_handle": ["4::aW..."]},
				},
				{"type": "BODY", "text": "Check this out"},
			],
		}
		result = parse_whatsapp_template_to_doc(data)
		assert result["header_media_handle"] == "4::aW..."
		assert result["header_type"] == "Image"

	def test_parse_positional_vars_detection(self):
		from whatsapp.whatsapp.api.utils import parse_whatsapp_template_to_doc

		data = {
			"name": "pos_template",
			"category": "UTILITY",
			"language": "en_US",
			"status": "APPROVED",
			"components": [
				{
					"type": "BODY",
					"text": "Hello {{1}}, order {{2}}",
					"example": {"body_text": [["John", "123"]]},
				}
			],
		}
		result = parse_whatsapp_template_to_doc(data)
		assert result["variable_format"] == "Positional"
		assert result["template_variables"][0]["variable_name"] == "1"

	def test_parse_named_vars_detection(self):
		from whatsapp.whatsapp.api.utils import parse_whatsapp_template_to_doc

		data = {
			"name": "named_template",
			"category": "UTILITY",
			"language": "en_US",
			"status": "APPROVED",
			"components": [
				{
					"type": "BODY",
					"text": "Hello {{name}}",
					"example": {"body_text_named_params": [{"param_name": "name", "example": "John"}]},
				}
			],
		}
		result = parse_whatsapp_template_to_doc(data)
		assert result["variable_format"] == "Named"

	def test_build_message_payload_header_params_json_string(self):
		from whatsapp.whatsapp.api.utils import build_template_message_payload

		doc = _make_mock_doc(
			template_name="doc_test",
			language="en_US",
			template_type="Utility",
			message="Here is your document",
			header_type="Document",
		)
		payload = build_template_message_payload(
			to="+1234567890",
			template_doc=doc,
			header_parameters='{"id": "media-id-123"}',
		)
		header_comp = next(c for c in payload["template"]["components"] if c["type"] == "header")
		assert header_comp["parameters"][0]["document"]["id"] == "media-id-123"


class TestEnumMaps:
	"""Meta spells these all-caps; storage follows the framework's Title Case convention."""

	def test_every_local_value_round_trips_back_to_meta(self):
		from whatsapp.whatsapp.api.utils import (
			BUTTON_TYPES,
			HEADER_TYPES,
			TEMPLATE_TYPES,
			_to_local,
			_to_meta,
		)

		for mapping in (TEMPLATE_TYPES, HEADER_TYPES, BUTTON_TYPES):
			for api_value, local in mapping.items():
				assert _to_local(mapping, api_value) == local
				assert _to_meta(mapping, local) == api_value

	def test_acronyms_keep_their_casing(self):
		from whatsapp.whatsapp.api.utils import BUTTON_TYPES, HEADER_TYPES

		assert HEADER_TYPES["GIF"] == "GIF"
		assert BUTTON_TYPES["URL"] == "URL"

	def test_unknown_api_value_falls_back_to_the_default(self):
		from whatsapp.whatsapp.api.utils import TEMPLATE_TYPES, _to_local

		assert _to_local(TEMPLATE_TYPES, "SOMETHING_NEW", "Utility") == "Utility"
		assert _to_local(TEMPLATE_TYPES, "") == ""

	def test_media_header_types_are_the_non_text_locals(self):
		from whatsapp.whatsapp.api.utils import HEADER_TYPES, MEDIA_HEADER_TYPES

		assert set(MEDIA_HEADER_TYPES) == set(HEADER_TYPES.values()) - {"Text"}


def _make_mock_doc(**kwargs):
	"""Build a simple object with attribute access to simulate a Frappe doc."""

	class MockDoc:
		def __init__(self, data):
			self.__dict__.update(data)
			if "template_variables_data" in data:
				self.template_variables = [
					MockDoc({"variable_name": v[0], "variable_example": v[1]})
					for v in data["template_variables_data"]
				]
				del self.template_variables_data
			else:
				self.template_variables = []
			if "buttons" not in data:
				self.buttons = []

	return MockDoc(kwargs)


class IntegrationTestRetiredLanguageCodePatch(IntegrationTestCase):
	"""`en_UK` has to fold into `en_GB` without tripping the unique index on templates."""

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		_ensure_language("en_UK")
		_ensure_language("en_GB")
		self.addCleanup(frappe.delete_doc, "WA Language", "en_UK", force=True)
		self.uid = frappe.generate_hash(length=6)
		self.template_name = f"_test_retired_{self.uid}"
		self.account = (
			frappe.get_doc(
				doctype="WA Account",
				app="whatsapp",
				account_name=f"_Test Retired Acc {self.uid}",
				status="Active",
				phone_id=f"phone_{self.uid}",
				business_id="test_business",
				app_id="test_app",
				access_token="test_token",
			)
			.insert()
			.name
		)

	def _make_template(self, language: str) -> str:
		return (
			frappe.get_doc(
				doctype="WA Template",
				template_label=self.template_name,
				template_name=self.template_name,
				template_type="Utility",
				language=language,
				message="Hello",
				whatsapp_account=self.account,
				# A template id short-circuits the push to Meta on insert.
				whatsapp_template_id=f"{language}_{self.uid}",
				status="Approved",
				variable_format="Named",
			)
			.insert()
			.name
		)

	def _make_message(self, template: str) -> str:
		profile = (
			frappe.get_doc(
				doctype="WA Profile",
				profile_name=f"_Test Retired Profile {self.uid}",
				phone_number=f"+1555{int(self.uid, 16) % 1000000:06d}",
				whatsapp_account=self.account,
			)
			.insert()
			.name
		)
		return (
			frappe.get_doc(
				doctype="WA Message",
				to=profile,
				direction="Incoming",
				whatsapp_account=self.account,
				whatsapp_template=template,
			)
			.insert()
			.name
		)

	def test_retired_row_is_renamed_when_the_replacement_is_free(self):
		template = self._make_template("en_UK")

		fix_invalid_language_codes()

		self.assertEqual(frappe.db.get_value("WA Template", template, "language"), "en_GB")

	def test_retired_row_is_dropped_when_the_replacement_already_exists(self):
		retired = self._make_template("en_UK")
		kept = self._make_template("en_GB")
		message = self._make_message(retired)

		fix_invalid_language_codes()

		self.assertFalse(frappe.db.exists("WA Template", retired))
		self.assertEqual(frappe.db.get_value("WA Template", kept, "language"), "en_GB")
		self.assertEqual(frappe.db.get_value("WA Message", message, "whatsapp_template"), kept)


class IntegrationTestVariableFields(IntegrationTestCase):
	def test_fields_carry_their_label(self):
		fields = {field["value"]: field["label"] for field in get_variable_fields("ToDo")}

		self.assertEqual(fields["status"], "Status")
		self.assertNotIn("description", fields)
		self.assertEqual(get_doctype_columns("ToDo"), list(fields))
