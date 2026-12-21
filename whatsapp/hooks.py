app_name = "whatsapp"
app_title = "WhatsApp Integration"
app_publisher = "Frappe Technologies Pvt. Ltd."
app_description = "Official Whatsapp Integration for Frappe Apps"
app_email = "developers@frappe.io"
app_license = "mit"

# Apps
# ------------------

# required_apps = []

add_to_apps_screen = [
	{
		"name": "whatsapp",
		"logo": "/assets/whatsapp/images/logo.svg",
		"title": "WhatsApp",
		"route": "/app/wa-settings",
		"has_permission": "whatsapp.whatsapp.api.permission.has_app_permission",
	}
]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/whatsapp/css/whatsapp.css"
# app_include_js = "/assets/whatsapp/js/whatsapp.js"

# include js, css files in header of web template
# web_include_css = "/assets/whatsapp/css/whatsapp.css"
# web_include_js = "/assets/whatsapp/js/whatsapp.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "whatsapp/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "whatsapp/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "whatsapp.utils.jinja_methods",
# 	"filters": "whatsapp.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "whatsapp.install.before_install"
after_install = [
	"whatsapp.install.setup_notification_channel",
	"whatsapp.install.seed_languages",
	"whatsapp.whatsapp.doctype.wa_profile.wa_profile.ensure_unique_phone_per_account",
]

# Migration
# ------------

after_migrate = [
	"whatsapp.install.setup_notification_channel",
	"whatsapp.install.seed_languages",
	"whatsapp.whatsapp.doctype.wa_profile.wa_profile.ensure_unique_phone_per_account",
]

# Uninstallation
# ------------

before_uninstall = "whatsapp.install.teardown_notification_channel"
# after_uninstall = "whatsapp.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "whatsapp.utils.before_app_install"
# after_app_install = "whatsapp.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "whatsapp.utils.before_app_uninstall"
# after_app_uninstall = "whatsapp.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "whatsapp.build.after_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "whatsapp.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }
#
# Hosts with their own access policy register a guard here; it is called before every
# client-facing message/template endpoint and throws to deny.
# whatsapp_access_guard = ["crm.api.whatsapp.validate_access"]

# Hosts that create records for some append-to doctypes themselves list them here; their
# append action rows then only switch that on, and this app neither runs nor shows them.
# whatsapp_managed_doctypes = ["CRM Lead", "CRM Deal"]

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

scheduler_events = {
	"daily": [
		"whatsapp.whatsapp.doctype.wa_template.wa_template.sync_all",
		"whatsapp.whatsapp.flows.sync.sync_active_accounts",
		"whatsapp.whatsapp.doctype.wa_account.wa_account.refresh_all_profiles",
		"whatsapp.whatsapp.media.retry_missing_media",
	],
}

# Testing
# -------

# before_tests = "whatsapp.install.before_tests"

# Extend DocType Class
# ------------------------------

extend_doctype_class = {"Notification": "whatsapp.whatsapp.notification_channel.WhatsAppNotificationMixin"}

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "whatsapp.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "whatsapp.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

ignore_links_on_delete = ["WA Log"]

# Request Events
# ----------------
# before_request = ["whatsapp.utils.before_request"]
# after_request = ["whatsapp.utils.after_request"]

# Job Events
# ----------
# before_job = ["whatsapp.utils.before_job"]
# after_job = ["whatsapp.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"whatsapp.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
export_python_type_annotations = True

# Require all whitelisted methods to have type annotations
require_type_annotated_api_methods = True

default_log_clearing_doctypes = {
	"WA Log": 60,
}

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []
