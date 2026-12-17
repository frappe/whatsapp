# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and Contributors
# See license.txt

from unittest.mock import patch

import frappe
import requests
from frappe.tests import IntegrationTestCase

from whatsapp.whatsapp.doctype.wa_account.wa_account import (
	WAAccount,
	check_webhook_subscription,
	ensure_webhook_subscription,
	get_account_usage,
	get_append_field_options,
	get_append_fields,
	get_managed_append_doctypes,
	get_settings_permissions,
	refresh_all_profiles,
	set_default_account,
	subscribe_webhook,
	unsubscribe_webhook,
)

CLIENT = "whatsapp.whatsapp.doctype.wa_account.wa_account._get_whatsapp_client"
PHOTO_DOWNLOAD = "whatsapp.whatsapp.doctype.wa_account.wa_account.requests.get"
RESOLVE = "whatsapp.whatsapp.api.outbound_url.socket.getaddrinfo"
PUBLIC_HOST = [(2, 1, 6, "", ("157.240.1.1", 443))]
PRIVATE_HOST = [(2, 1, 6, "", ("10.0.0.5", 443))]
SUBSCRIBED = {"data": [{"whatsapp_business_api_data": {"id": "app_1", "name": "My App"}}]}
UNSUBSCRIBED = {"data": []}

# On IntegrationTestCase, the doctype test records and all
# link-field test record dependencies are recursively loaded
# Use these module variables to add/remove to/from that list
EXTRA_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]
IGNORE_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]


class IntegrationTestWAAccount(IntegrationTestCase):
	"""
	Integration tests for WAAccount.
	Use this class for testing interactions between multiple components.
	"""

	def setUp(self):
		super().setUp()
		# Photo URLs in these tests name real hosts; resolve them without the network.
		self.enterContext(patch(RESOLVE, return_value=PUBLIC_HOST))

	def _account(self, suffix, **fields):
		# IntegrationTestCase rolls back once per class, not per test, so accounts
		# outlive the test that made them. Namespace them to avoid collisions.
		return frappe.get_doc(
			{
				"doctype": "WA Account",
				"account_name": f"_Test {self._testMethodName} {suffix}",
				"app": "whatsapp",
				"status": "Active",
				"phone_id": f"1555{frappe.generate_hash(length=10)}",
				"access_token": "test_token",
				**fields,
			}
		).insert()

	def test_any_account_can_be_deleted(self):
		first = self._account("A")
		second = self._account("B")

		first.delete()
		second.delete()

		self.assertFalse(frappe.db.exists("WA Account", {"name": ("in", [first.name, second.name])}))

	@patch("whatsapp.whatsapp.doctype.wa_account.wa_account._get_whatsapp_client")
	def test_deleting_an_account_unsubscribes_the_app_from_its_waba(self, get_client):
		self._account("A")
		account = self._account("B")
		account.db_set("business_id", "waba_deleted")

		account.delete()

		get_client.return_value.unsubscribe_app.assert_called_once_with()

	@patch("whatsapp.whatsapp.doctype.wa_account.wa_account._get_whatsapp_client")
	def test_deleting_one_of_two_accounts_on_a_waba_keeps_the_subscription(self, get_client):
		first = self._account("A")
		second = self._account("B")
		first.db_set("business_id", "waba_shared")
		second.db_set("business_id", "waba_shared")

		second.delete()

		get_client.return_value.unsubscribe_app.assert_not_called()

	@patch("whatsapp.whatsapp.doctype.wa_account.wa_account._get_whatsapp_client")
	def test_a_meta_error_does_not_stop_the_delete(self, get_client):
		get_client.return_value.unsubscribe_app.side_effect = requests.HTTPError("Code 190: bad token")
		self._account("A")
		account = self._account("B")
		account.db_set("business_id", "waba_bad_token")

		account.delete()

		self.assertFalse(frappe.db.exists("WA Account", account.name))

	@patch("whatsapp.whatsapp.doctype.wa_account.wa_account._get_whatsapp_client")
	def test_an_account_without_a_token_is_deleted_without_calling_meta(self, get_client):
		account = self._account("A", access_token=None)
		account.db_set("business_id", "waba_no_token")

		account.delete()

		self.assertFalse(frappe.db.exists("WA Account", account.name))
		get_client.assert_not_called()

	def test_app_must_be_installed(self):
		with self.assertRaisesRegex(frappe.ValidationError, "not installed"):
			self._account("A", app="no_such_app")

	def test_app_cannot_change_after_insert(self):
		account = self._account("A")
		account.app = "frappe"

		with self.assertRaises(frappe.ValidationError):
			account.save()

	def test_a_new_default_clears_the_apps_previous_default(self):
		previous = self._account("previous", is_default=1)
		other_app = self._account("other app", app="frappe", is_default=1)

		self._account("new", is_default=1)

		self.assertFalse(frappe.db.get_value("WA Account", previous.name, "is_default"))
		self.assertTrue(frappe.db.get_value("WA Account", other_app.name, "is_default"))

	def test_disabling_the_default_clears_it(self):
		account = self._account("default", is_default=1)

		account.disabled = 1
		account.save()

		self.assertFalse(account.is_default)

	def test_set_default_account_makes_it_the_apps_default(self):
		previous = self._account("previous", is_default=1)
		account = self._account("next")

		set_default_account(account.name)

		self.assertTrue(frappe.db.get_value("WA Account", account.name, "is_default"))
		self.assertFalse(frappe.db.get_value("WA Account", previous.name, "is_default"))

	def test_set_default_account_needs_write_permission(self):
		account = self._account("guarded")
		frappe.set_user("Guest")
		self.addCleanup(frappe.set_user, "Administrator")

		with self.assertRaises(frappe.PermissionError):
			set_default_account(account.name)

	def test_phone_id_is_required(self):
		with self.assertRaises(frappe.MandatoryError):
			self._account("A", phone_id="")

	def test_two_accounts_cannot_share_a_phone_id(self):
		first = self._account("A")

		with self.assertRaises(frappe.UniqueValidationError):
			self._account("B", phone_id=first.phone_id)

	def test_append_action_reject_a_field_the_target_doctype_lacks(self):
		account = self._account("A")
		account.update(
			{"append_to": "Contact", "sender_field": "mobile_no", "sender_name_field": "no_such_field"}
		)

		with self.assertRaises(frappe.ValidationError):
			account.save()

	def test_append_action_reject_a_field_that_cannot_hold_the_value(self):
		account = self._account("A")
		account.update({"append_to": "Contact", "sender_field": "mobile_no", "timestamp_field": "first_name"})

		with self.assertRaises(frappe.ValidationError):
			account.save()

	def test_append_action_reject_a_child_table_target(self):
		account = self._account("A")
		account.update({"append_to": "DocField", "sender_field": "fieldname"})

		with self.assertRaisesRegex(frappe.ValidationError, "cannot append to DocField"):
			account.save()

	def test_append_action_reject_a_single_target(self):
		account = self._account("A")
		account.update({"append_to": "System Settings", "sender_field": "app_name"})

		with self.assertRaisesRegex(frappe.ValidationError, "cannot append to System Settings"):
			account.save()

	def test_append_action_accept_a_mapping_the_target_doctype_supports(self):
		account = self._account("A")
		account.update(
			{"append_to": "Contact", "sender_field": "mobile_no", "sender_name_field": "first_name"}
		)

		account.save()

		self.assertEqual(frappe.db.get_value("WA Account", account.name, "sender_field"), "mobile_no")

	@patch("frappe.enqueue_doc")
	def test_new_credentials_queue_a_profile_refresh(self, enqueue_doc):
		account = self._account("A")
		enqueue_doc.reset_mock()
		account.access_token = "new_token"

		account.save()

		enqueue_doc.assert_called_once_with(
			"WA Account", account.name, "refresh_profile", enqueue_after_commit=True
		)

	@patch("frappe.enqueue_doc")
	def test_an_unrelated_save_does_not_refresh_the_profile(self, enqueue_doc):
		account = self._account("A")
		enqueue_doc.reset_mock()
		account.auto_read_receipts = 1

		account.save()

		enqueue_doc.assert_not_called()

	@patch(PHOTO_DOWNLOAD)
	@patch(CLIENT)
	def test_refresh_profile_stores_the_number_and_a_public_photo(self, get_client, download):
		_meta_profile(get_client, download)
		account = self._account("A")

		account.refresh_profile()

		account.reload()
		self.assertEqual(account.display_phone_number, "+91 80 4567 1200")
		photo = frappe.get_doc("File", {"file_url": account.profile_photo})
		self.assertFalse(photo.is_private)
		self.assertEqual(
			(photo.attached_to_doctype, photo.attached_to_name, photo.attached_to_field),
			("WA Account", account.name, "profile_photo"),
		)

	@patch(PHOTO_DOWNLOAD)
	@patch(CLIENT)
	def test_an_unchanged_photo_is_not_stored_twice(self, get_client, download):
		_meta_profile(get_client, download)
		account = self._account("A")

		account.refresh_profile()
		account.refresh_profile()

		self.assertEqual(
			frappe.db.count("File", {"attached_to_doctype": "WA Account", "attached_to_name": account.name}),
			1,
		)

	@patch(PHOTO_DOWNLOAD)
	@patch(CLIENT)
	def test_a_changed_photo_replaces_the_stored_file(self, get_client, download):
		_meta_profile(get_client, download)
		account = self._account("A")
		account.refresh_profile()
		download.return_value.content = b"\x89PNG\r\n\x1a\nnew profile"

		account.refresh_profile()

		account.reload()
		files = frappe.get_all(
			"File",
			filters={"attached_to_doctype": "WA Account", "attached_to_name": account.name},
			pluck="file_url",
		)
		self.assertEqual(files, [account.profile_photo])

	@patch(PHOTO_DOWNLOAD)
	@patch(CLIENT)
	def test_a_removed_photo_deletes_the_stored_file(self, get_client, download):
		_meta_profile(get_client, download)
		account = self._account("A")
		account.refresh_profile()
		get_client.return_value.get_business_profile.return_value = {"data": [{}]}

		account.refresh_profile()

		account.reload()
		self.assertFalse(account.profile_photo)
		self.assertFalse(
			frappe.db.exists("File", {"attached_to_doctype": "WA Account", "attached_to_name": account.name})
		)

	@patch(PHOTO_DOWNLOAD)
	@patch(CLIENT)
	def test_a_photo_on_a_private_host_is_not_downloaded(self, get_client, download):
		_meta_profile(get_client, download)
		account = self._account("A")

		with patch(RESOLVE, return_value=PRIVATE_HOST):
			account.refresh_profile()

		download.assert_not_called()
		self.assertFalse(frappe.db.get_value("WA Account", account.name, "profile_photo"))

	@patch(PHOTO_DOWNLOAD)
	@patch(CLIENT)
	def test_a_photo_url_that_is_not_https_is_not_downloaded(self, get_client, download):
		_meta_profile(get_client, download)
		get_client.return_value.get_business_profile.return_value = {
			"data": [{"profile_picture_url": "http://pps.whatsapp.net/v/photo.png"}]
		}
		account = self._account("A")

		account.refresh_profile()

		download.assert_not_called()

	@patch(PHOTO_DOWNLOAD)
	@patch(CLIENT)
	def test_a_photo_host_that_cannot_be_looked_up_keeps_the_stored_profile(self, get_client, download):
		_meta_profile(get_client, download)
		account = self._account("A")

		with patch(RESOLVE, side_effect=UnicodeError("label too long")):
			account.refresh_profile()

		download.assert_not_called()

	@patch(PHOTO_DOWNLOAD)
	@patch(CLIENT)
	def test_a_photo_download_does_not_follow_a_redirect(self, get_client, download):
		_meta_profile(get_client, download)
		download.return_value.is_redirect = True
		account = self._account("A")

		account.refresh_profile()

		self.assertFalse(download.call_args.kwargs["allow_redirects"])
		self.assertFalse(frappe.db.get_value("WA Account", account.name, "profile_photo"))

	@patch(PHOTO_DOWNLOAD)
	@patch(CLIENT)
	def test_a_meta_error_keeps_the_stored_profile_and_logs_a_warning(self, get_client, download):
		account = self._account("A")
		account.db_set({"display_phone_number": "+1 415 555 0134", "profile_photo": "/private/files/old.png"})
		get_client.return_value.get_phone_number.side_effect = requests.HTTPError("Code 190: bad token")

		account.refresh_profile()

		account.reload()
		self.assertEqual(account.display_phone_number, "+1 415 555 0134")
		self.assertEqual(account.profile_photo, "/private/files/old.png")
		self.assertTrue(frappe.db.exists("WA Log", {"account": account.name, "level": "Warning"}))

	@patch.object(WAAccount, "refresh_profile", autospec=True)
	def test_the_daily_refresh_skips_disabled_accounts(self, refresh_profile):
		enabled = self._account("A")
		disabled = self._account("B", disabled=1)

		refresh_all_profiles()

		refreshed = {call.args[0].name for call in refresh_profile.call_args_list}
		self.assertIn(enabled.name, refreshed)
		self.assertNotIn(disabled.name, refreshed)

	def test_field_options_only_offer_fields_that_can_hold_the_value(self):
		message_fields = {option["value"] for option in get_append_field_options("ToDo", "message_field")}
		timestamp_fields = {option["value"] for option in get_append_field_options("ToDo", "timestamp_field")}

		self.assertIn("description", message_fields)
		self.assertNotIn("date", message_fields)
		self.assertIn("date", timestamp_fields)
		self.assertNotIn("description", timestamp_fields)

	def test_field_options_are_filtered_by_what_was_typed(self):
		options = [
			option["value"] for option in get_append_field_options("Contact", "sender_field", txt="mobile")
		]

		self.assertIn("mobile_no", options)
		self.assertTrue(all("mobile" in option for option in options))

	def test_append_fields_answer_every_picker_in_one_call(self):
		fields = get_append_fields("ToDo")

		self.assertEqual(
			set(fields), {"message_field", "sender_field", "sender_name_field", "timestamp_field"}
		)
		self.assertIn("description", {option["value"] for option in fields["message_field"]})
		self.assertIn("date", {option["value"] for option in fields["timestamp_field"]})

	def test_field_options_are_empty_until_a_doctype_is_chosen(self):
		self.assertEqual(get_append_field_options("", "sender_field"), [])

	@patch("whatsapp.whatsapp.doctype.wa_account.wa_account._get_whatsapp_client")
	def test_subscription_check_matches_the_expected_app(self, get_client):
		get_client.return_value.get_subscribed_apps.return_value = {
			"data": [{"whatsapp_business_api_data": {"id": "app_1", "name": "My App"}}]
		}
		account = self._account("1")
		account.db_set({"business_id": "waba_1", "app_id": "app_1"})

		result = check_webhook_subscription(account.name)

		self.assertTrue(result["subscribed"])
		self.assertEqual(result["subscribed_apps"][0]["name"], "My App")

	@patch("whatsapp.whatsapp.doctype.wa_account.wa_account._get_whatsapp_client")
	def test_subscription_check_reports_a_different_app_as_unsubscribed(self, get_client):
		get_client.return_value.get_subscribed_apps.return_value = {
			"data": [{"whatsapp_business_api_data": {"id": "app_1", "name": "Meta Test App"}}]
		}
		account = self._account("1")
		account.db_set({"business_id": "waba_1", "app_id": "app_9"})

		self.assertFalse(check_webhook_subscription(account.name)["subscribed"])

	def test_subscription_check_needs_a_business_id(self):
		account = self._account("1")
		self.assertRaises(frappe.ValidationError, check_webhook_subscription, account.name)

	@patch("whatsapp.whatsapp.doctype.wa_account.wa_account._get_whatsapp_client")
	def test_subscription_check_surfaces_meta_errors(self, get_client):
		get_client.return_value.get_subscribed_apps.side_effect = requests.HTTPError("Code 190: bad token")
		account = self._account("1")
		account.db_set("business_id", "waba_1")

		with self.assertRaises(frappe.ValidationError) as ctx:
			check_webhook_subscription(account.name)
		self.assertIn("Code 190", str(ctx.exception))

	@patch("whatsapp.whatsapp.doctype.wa_account.wa_account._get_whatsapp_client")
	def test_subscribe_posts_to_meta_then_rechecks(self, get_client):
		client = get_client.return_value
		client.subscribe_app.return_value = {"success": True}
		client.get_subscribed_apps.return_value = {
			"data": [{"whatsapp_business_api_data": {"id": "app_1", "name": "My App"}}]
		}
		account = self._account("1")
		account.db_set({"business_id": "waba_1", "app_id": "app_1"})

		result = subscribe_webhook(account.name)

		client.subscribe_app.assert_called_once_with()
		self.assertTrue(result["subscribed"])

	@patch("whatsapp.whatsapp.doctype.wa_account.wa_account._get_whatsapp_client")
	def test_subscribe_surfaces_meta_errors(self, get_client):
		get_client.return_value.subscribe_app.side_effect = requests.HTTPError("Code 200: missing permission")
		account = self._account("1")
		account.db_set("business_id", "waba_1")

		with self.assertRaises(frappe.ValidationError) as ctx:
			subscribe_webhook(account.name)
		self.assertIn("Code 200", str(ctx.exception))

	@patch(CLIENT)
	def test_ensure_leaves_a_subscribed_account_alone(self, get_client):
		client = get_client.return_value
		client.get_subscribed_apps.return_value = SUBSCRIBED
		account = self._account("1")
		account.db_set({"business_id": "waba_1", "app_id": "app_1"})

		result = ensure_webhook_subscription(account.name)

		client.subscribe_app.assert_not_called()
		self.assertTrue(result["subscribed"])
		self.assertEqual(result["action"], "none")

	@patch(CLIENT)
	def test_ensure_subscribes_an_unsubscribed_account(self, get_client):
		client = get_client.return_value
		client.get_subscribed_apps.side_effect = [UNSUBSCRIBED, SUBSCRIBED]
		account = self._account("1")
		account.db_set({"business_id": "waba_1", "app_id": "app_1"})

		result = ensure_webhook_subscription(account.name)

		client.subscribe_app.assert_called_once_with()
		self.assertTrue(result["subscribed"])
		self.assertEqual(result["action"], "subscribed")

	@patch(CLIENT)
	def test_ensure_returns_a_meta_error_instead_of_throwing(self, get_client):
		client = get_client.return_value
		client.get_subscribed_apps.return_value = UNSUBSCRIBED
		client.subscribe_app.side_effect = requests.HTTPError("Code 200: missing permission")
		account = self._account("1")
		account.db_set("business_id", "waba_1")

		result = ensure_webhook_subscription(account.name)

		self.assertFalse(result["subscribed"])
		self.assertIn("Code 200", result["error"])

	def test_ensure_without_a_business_id_reports_instead_of_throwing(self):
		account = self._account("1")

		result = ensure_webhook_subscription(account.name)

		self.assertFalse(result["subscribed"])
		self.assertTrue(result["error"])

	@patch(CLIENT)
	def test_check_names_other_accounts_on_the_same_waba(self, get_client):
		get_client.return_value.get_subscribed_apps.return_value = SUBSCRIBED
		first, second = self._account("1"), self._account("2")
		first.db_set("business_id", "waba_shared")
		second.db_set("business_id", "waba_shared")

		result = check_webhook_subscription(first.name)

		self.assertEqual(result["shared_with"], [second.account_name])

	@patch(CLIENT)
	def test_unsubscribe_removes_the_app_then_rechecks(self, get_client):
		client = get_client.return_value
		client.get_subscribed_apps.return_value = UNSUBSCRIBED
		account = self._account("1")
		account.db_set({"business_id": "waba_1", "app_id": "app_1"})

		result = unsubscribe_webhook(account.name)

		client.unsubscribe_app.assert_called_once_with()
		self.assertFalse(result["subscribed"])

	@patch(CLIENT)
	def test_unsubscribe_surfaces_meta_errors(self, get_client):
		get_client.return_value.unsubscribe_app.side_effect = requests.HTTPError("Code 100: bad waba")
		account = self._account("1")
		account.db_set("business_id", "waba_1")

		with self.assertRaises(frappe.ValidationError) as ctx:
			unsubscribe_webhook(account.name)
		self.assertIn("Code 100", str(ctx.exception))

	@patch(CLIENT)
	def test_ensure_returns_an_unreachable_meta_instead_of_throwing(self, get_client):
		get_client.return_value.get_subscribed_apps.side_effect = requests.ConnectionError("timed out")
		account = self._account("1")
		account.db_set("business_id", "waba_1")

		result = ensure_webhook_subscription(account.name)

		self.assertFalse(result["subscribed"])
		self.assertIn("timed out", result["error"])

	def test_webhook_changes_accept_only_post(self):
		for method in (subscribe_webhook, unsubscribe_webhook, ensure_webhook_subscription):
			self.assertEqual(list(frappe.allowed_http_methods_for_whitelisted_func[method]), ["POST"])

	def _log(self, account: str) -> str:
		return (
			frappe.get_doc(doctype="WA Log", level="Info", event_type="API", message="x", account=account)
			.insert(ignore_permissions=True)
			.name
		)

	def test_account_usage_counts_what_blocks_a_delete(self):
		account = self._account("1")
		self._log(account.name)

		usage = get_account_usage(account.name)

		self.assertNotIn("WA Log", usage)
		self.assertEqual(usage["WA Message"], 0)

	def test_logs_do_not_block_deleting_their_account(self):
		account = self._account("1")
		log = self._log(account.name)

		frappe.delete_doc("WA Account", account.name)

		self.assertFalse(frappe.db.exists("WA Account", account.name))
		self.assertEqual(frappe.db.get_value("WA Log", log, "account"), account.name)

	def test_settings_permissions_cover_every_tab(self):
		permissions = get_settings_permissions()

		for doctype in ("WA Template", "WA Flow", "WA Account", "WA Settings"):
			self.assertEqual(set(permissions[doctype]), {"read", "write"})
		self.assertTrue(permissions["WA Account"]["write"])

	def test_settings_endpoints_run_the_host_guards(self):
		account = self._account("1")
		get_hooks = frappe.get_hooks

		def hooks(name, *args, **kwargs):
			if name == "whatsapp_access_guard":
				return [f"{__name__}._deny"]
			return get_hooks(name, *args, **kwargs)

		with patch("frappe.get_hooks", side_effect=hooks):
			self.assertRaises(frappe.PermissionError, get_settings_permissions)
			self.assertRaises(frappe.PermissionError, get_account_usage, account.name)

	def test_an_apps_own_managed_doctypes_stay_choosable_in_its_account_form(self):
		managed = {"crm": ["CRM Lead", "CRM Deal"], "helpdesk": ["HD Ticket"]}
		get_hooks = frappe.get_hooks

		def hooks(name, *args, app_name=None, **kwargs):
			if name != "whatsapp_managed_doctypes":
				return get_hooks(name, *args, app_name=app_name, **kwargs)
			return managed.get(app_name, []) if app_name else [d for ds in managed.values() for d in ds]

		with patch("frappe.get_hooks", side_effect=hooks):
			self.assertEqual(get_managed_append_doctypes(), ["CRM Lead", "CRM Deal", "HD Ticket"])
			self.assertEqual(get_managed_append_doctypes("crm"), ["HD Ticket"])


def _deny():
	frappe.throw("Not permitted", frappe.PermissionError)


def _meta_profile(get_client, download):
	get_client.return_value.get_phone_number.return_value = {"display_phone_number": "+91 80 4567 1200"}
	get_client.return_value.get_business_profile.return_value = {
		"data": [{"profile_picture_url": "https://pps.whatsapp.net/v/photo.png"}]
	}
	download.return_value.is_redirect = False
	download.return_value.content = b"\x89PNG\r\n\x1a\nprofile"
	download.return_value.headers = {"Content-Type": "image/png"}


class IntegrationTestAppendToPermission(IntegrationTestCase):
	"""Saving an account checks create permission on its Append to DocType."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.addClassCleanup(drop_permission_cache, "WA Account")
		cls.user = make_user_with_rights({"WA Account": ("read", "write", "create")})

	def tearDown(self):
		frappe.set_user("Administrator")

	def _account(self, **fields):
		return frappe.get_doc(
			{
				"doctype": "WA Account",
				"account_name": f"_Test {self._testMethodName} {frappe.generate_hash(length=5)}",
				"app": "whatsapp",
				"status": "Active",
				"phone_id": f"1555{frappe.generate_hash(length=10)}",
				"access_token": "test_token",
				**fields,
			}
		).insert()

	def test_a_doctype_the_user_cannot_create_is_refused(self):
		frappe.set_user(self.user)
		with self.assertRaisesRegex(frappe.PermissionError, "you cannot create Role records"):
			self._account(append_to="Role", sender_field="role_name")

	def test_a_doctype_the_user_can_create_is_accepted(self):
		frappe.set_user(self.user)
		account = self._account(append_to="ToDo")

		self.assertEqual(frappe.db.get_value("WA Account", account.name, "append_to"), "ToDo")

	def test_changing_the_doctype_of_an_existing_account_is_checked(self):
		frappe.set_user(self.user)
		account = self._account(append_to="ToDo")
		account.append_to = "Role"

		with self.assertRaisesRegex(frappe.PermissionError, "you cannot create Role records"):
			account.save()

	def test_other_changes_keep_a_doctype_someone_else_picked(self):
		account = self._account(append_to="Role", sender_field="role_name")

		frappe.set_user(self.user)
		account.reload()
		account.auto_read_receipts = 1
		account.save()

		self.assertEqual(frappe.db.get_value("WA Account", account.name, "append_to"), "Role")


def make_user_with_rights(rights: dict[str, tuple[str, ...]]) -> str:
	"""A desk user whose only role has these rights, and the rights every user has."""
	from frappe.permissions import add_permission, update_permission_property

	uid = frappe.generate_hash(length=6)
	role = frappe.get_doc(doctype="Role", role_name=f"_Test WA Role {uid}", desk_access=1).insert().name
	for doctype, ptypes in rights.items():
		add_permission(doctype, role, 0, ptypes[0])
		for ptype in ptypes[1:]:
			update_permission_property(doctype, role, 0, ptype, 1)
	return (
		frappe.get_doc(
			doctype="User",
			email=f"_test_wa_{uid}@example.com",
			first_name="Test WA",
			send_welcome_email=0,
			roles=[{"role": role}],
		)
		.insert()
		.name
	)


def drop_permission_cache(*doctypes: str) -> None:
	# Runs before the class rollback; roll back first so cached permissions match the database.
	frappe.db.rollback()
	for doctype in doctypes:
		frappe.clear_cache(doctype=doctype)
