# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""Conversation API: read a document's WhatsApp messages, and send/react from it.

The read's scope is handed in as `[doctype, docname]` references and each one is
permission-checked, so a host decides what a "conversation" is without this app knowing
anything about that host. The wire model uses the DocType's own field names, unrenamed.
"""

import frappe
from frappe import _
from frappe.model.document import Document

from whatsapp.whatsapp.api.utils import (
	humanize_error_message,
	log,
	mime_type_for_content_type,
	parse_template_parameters,
	run_access_guards,
)
from whatsapp.whatsapp.doctype.wa_profile.wa_profile import (
	get_or_create_profile,
	link_profile,
	normalize_phone,
)
from whatsapp.whatsapp.flows.answers import FlowAnswers, response_outline
from whatsapp.whatsapp.flows.outline import FlowOutline
from whatsapp.whatsapp.flows.send import interactive_flow_screen, parse_flow_data
from whatsapp.whatsapp.flows.template_button import button_view

MESSAGE_FIELDS = [
	"name",
	"direction",
	"to",
	"from",
	"mime_type",
	"is_template",
	"media_url",
	"whatsapp_template",
	"message_id",
	"context_message_id",
	"reply_to_message",
	"creation",
	"message",
	"status",
	"reference_doctype",
	"reference_docname",
	"template_body_parameters",
	"template_header_parameters",
	"reaction",
	"error_message",
	"flow",
	"flow_cta",
	"flow_template",
	"flow_response",
	"flow_sensitive_keys",
]


@frappe.whitelist()
def get_messages(references: str) -> list[dict]:
	"""Return the WhatsApp Messages of the given reference documents: those filed under
	them, and the messages of a conversation (WA Profile) linked to them. A linked
	conversation leaves out a message filed under another document the user cannot read.

	`references` is a client-supplied JSON list of `[doctype, docname]` pairs, so every
	pair is checked for existence and read permission first.

	Each incoming message also names its writer, from the WA Profile in `to`:
	`sender_name` (the name the contact set in WhatsApp, "" when WhatsApp sent none) and
	`sender_phone`. Outgoing messages have neither key.
	"""
	run_access_guards()

	pairs = _validate_references(references)
	if not pairs:
		return []

	by_name = {}
	for reference_doctype, reference_docname in pairs:
		for message in frappe.get_all(
			"WA Message",
			filters={
				"reference_doctype": reference_doctype,
				"reference_docname": reference_docname,
			},
			fields=MESSAGE_FIELDS,
			order_by="creation asc, name asc",
		):
			by_name[message["name"]] = message

	if profiles := _linked_profiles(pairs):
		readable = dict.fromkeys(pairs, True)
		for message in frappe.get_all(
			"WA Message",
			filters={"to": ["in", profiles]},
			fields=MESSAGE_FIELDS,
			order_by="creation asc, name asc",
		):
			if message["name"] not in by_name and can_read_filing(
				(message.get("reference_doctype"), message.get("reference_docname")), readable
			):
				by_name[message["name"]] = message

	messages = list(by_name.values())
	for message in messages:
		message["error_message"] = humanize_error_message(message.get("error_message"))

	messages = _fold_reactions(messages)
	_render_templates(messages)
	_describe_flows(messages)
	_resolve_replies(messages)
	_attach_file_details(messages)
	_attach_senders(messages)

	return messages


@frappe.whitelist()
def send_message(
	to: str,
	message: str = "",
	attach: str | None = None,
	content_type: str = "text",
	reply_to: str | None = None,
	reference_doctype: str | None = None,
	reference_docname: str | None = None,
	account: str | None = None,
) -> str:
	"""Send a text or media message and return the created WhatsApp Message's name.

	A reply goes to the conversation of the message it quotes, whatever `to` and `account` say.
	"""
	run_access_guards()

	if not (message or "").strip() and not attach:
		frappe.throw(_("Cannot send an empty message."))

	_validate_send_scope(reference_doctype, reference_docname)

	# Before anything is created: an attachment resolving to no File would otherwise leave
	# a message with no body and no media.
	file_docname = _resolve_attachment(attach) if attach else None

	reply_target = _get_permitted_message(reply_to) if reply_to else None
	profile_name = _resolve_conversation(
		reply_target.to if reply_target else to, reference_doctype, reference_docname, account
	)

	doc = frappe.new_doc("WA Message")
	doc.update(
		{
			"reference_doctype": reference_doctype,
			"reference_docname": reference_docname,
			# The caption for media; never fall back to the file URL, which would be
			# sent verbatim as a text message.
			"message": message or "",
			"to": profile_name,
		}
	)

	if reply_target:
		doc.context_message_id = _acknowledged_message_id(reply_target, _("reply to"))

	if attach:
		doc.attach = file_docname

	doc.insert(ignore_permissions=True)

	if attach:
		# media_url is read-only, and this mime_type is only a pre-send display value —
		# _send overwrites it with the File's real content type.
		frappe.db.set_value("WA Message", doc.name, "media_url", attach, update_modified=False)
		frappe.db.set_value(
			"WA Message",
			doc.name,
			"mime_type",
			mime_type_for_content_type(content_type),
			update_modified=False,
		)
		doc.reload()

	_submit(doc, f"Failed to send message to {profile_name}")
	return doc.name


@frappe.whitelist()
def react_to_message(message: str, emoji: str) -> str:
	"""React to a message with `emoji` and return the created reaction message's name.

	A reaction is its own message document; `get_messages` folds it back onto its target.
	"""
	run_access_guards()

	target = _get_permitted_message(message)
	context_message_id = _acknowledged_message_id(target, _("react to"))

	doc = frappe.new_doc("WA Message")
	doc.update(
		{
			"reference_doctype": target.reference_doctype,
			"reference_docname": target.reference_docname,
			"message": emoji,
			"reaction": emoji,
			"to": target.to,
			"context_message_id": context_message_id,
		}
	)
	doc.insert(ignore_permissions=True)

	_submit(doc, f"Failed to send reaction to message {target.name}")
	return doc.name


@frappe.whitelist()
def send_template(
	template: str,
	to: str,
	reference_doctype: str | None = None,
	reference_docname: str | None = None,
	account: str | None = None,
) -> str:
	"""Send an approved template and return the created WhatsApp Message's name."""
	run_access_guards()

	_validate_send_scope(reference_doctype, reference_docname)
	_validate_template_for_reference(template, reference_doctype)
	_validate_template_is_approved(template)

	profile_name = _resolve_conversation(to, reference_doctype, reference_docname, account)
	_validate_template_account(template, profile_name)

	doc = frappe.new_doc("WA Message")
	doc.update(
		{
			"reference_doctype": reference_doctype,
			"reference_docname": reference_docname,
			"is_template": True,
			"message": "Template message",
			"whatsapp_template": template,
			"to": profile_name,
		}
	)
	doc.insert(ignore_permissions=True)

	_submit(doc, f"Failed to send template {template} to {profile_name}")
	return doc.name


@frappe.whitelist(methods=["POST"])
def send_flow(
	flow: str,
	to: str,
	body: str,
	cta: str = "Open",
	screen: str | None = None,
	data: str | None = None,
	mode: str = "published",
	reference_doctype: str | None = None,
	reference_docname: str | None = None,
	account: str | None = None,
) -> str:
	"""Send an interactive Flow message and return the created WhatsApp Message's name.

	`screen` defaults to the Flow's first entry screen, and `mode="draft"` sends a Draft Flow for testing.
	"""
	run_access_guards()

	_validate_send_scope(reference_doctype, reference_docname)
	if not (body or "").strip():
		frappe.throw(_("A Flow message needs a body."))
	screen = interactive_flow_screen(flow, screen, mode)
	action_data = parse_flow_data(data)

	profile_name = _resolve_conversation(to, reference_doctype, reference_docname, account)

	doc = frappe.new_doc("WA Message")
	doc.update(
		{
			"reference_doctype": reference_doctype,
			"reference_docname": reference_docname,
			"message": body,
			"flow": flow,
			"flow_cta": cta,
			"flow_screen": screen,
			"flow_action_data": action_data,
			"flow_mode": mode.title(),
			"to": profile_name,
		}
	)
	doc.insert(ignore_permissions=True)  # nosemgrep: frappe-ignore-permissions -- scope, Flow checked above

	_submit(doc, f"Failed to send Flow {flow} to {profile_name}")
	return doc.name


@frappe.whitelist()
def get_conversation(reference_doctype: str, reference_docname: str, to: str) -> dict:
	"""Which account a send from this record to `to` goes out on. `to` is a phone number or,
	as `send_message` takes it, a WA Profile name.

	`{"account": name}` when the given or a linked conversation or the only serving account decides it.
	Otherwise `{"account": None, "accounts": [...], "default": name or None, "can_set_default": bool}`:
	the app's default is a preselection the user can still change.
	"""
	run_access_guards()
	_validate_reference(reference_doctype, reference_docname)

	accounts = frappe.get_all(
		"WA Account",
		filters=_serving_filters(reference_doctype),
		fields=["name", "account_name", "display_phone_number", "profile_photo"],
		order_by="creation asc",
	)
	names = [account.name for account in accounts]
	if to and (given := frappe.db.get_value("WA Profile", to, "whatsapp_account")) in names:
		return {"account": given}
	if profile := _linked_conversation(to, reference_doctype, reference_docname, names):
		return {"account": frappe.db.get_value("WA Profile", profile, "whatsapp_account")}
	if len(accounts) == 1:
		return {"account": accounts[0].name}
	return {
		"account": None,
		"accounts": accounts,
		"default": _default_account(names),
		"can_set_default": bool(frappe.has_permission("WA Account", "write")),
	}


def _validate_references(references: str) -> list[tuple[str, str]]:
	"""Parse the client-supplied reference list, dropping duplicates.

	The security boundary of `get_messages`: the caller chooses the scope, so every pair
	is checked for existence and read permission.
	"""
	try:
		parsed = frappe.parse_json(references or "[]") or []
	except ValueError:
		frappe.throw(_("references must be a JSON list of [doctype, docname] pairs."))

	if not isinstance(parsed, list):
		frappe.throw(_("references must be a JSON list of [doctype, docname] pairs."))

	pairs = []
	for reference in parsed:
		if not isinstance(reference, list | tuple) or len(reference) != 2 or not all(reference):
			frappe.throw(_("Each reference must be a [doctype, docname] pair."))
		_validate_reference(reference[0], reference[1])
		pairs.append((reference[0], reference[1]))

	return list(dict.fromkeys(pairs))


def can_read_filing(filing: tuple[str | None, str | None], readable: dict) -> bool:
	"""True unless a message's filing, its (reference_doctype, reference_docname), is a document
	the user cannot read.

	A number's conversation can be linked to several records, so a record the user can read
	must not show what was filed under one they cannot. `readable` caches each answer. Public so
	that an app counting a record's messages counts what `get_messages` shows.
	"""
	if not all(filing):
		return True
	if filing not in readable:
		if frappe.db.exists(*filing):
			readable[filing] = frappe.has_permission(filing[0], "read", filing[1])
		else:
			readable[filing] = True
	return readable[filing]


def _linked_profiles(pairs: list[tuple[str, str]]) -> list[str]:
	profiles = []
	for link_doctype, link_name in pairs:
		profiles += frappe.get_all(
			"Dynamic Link",
			filters={"parenttype": "WA Profile", "link_doctype": link_doctype, "link_name": link_name},
			pluck="parent",
		)
	return list(dict.fromkeys(profiles))


def _validate_reference(reference_doctype: str, reference_docname: str) -> None:
	"""Throw unless the reference document exists and the session user may read it."""
	if not frappe.db.exists("DocType", reference_doctype):
		frappe.throw(_("DocType {0} does not exist.").format(reference_doctype), frappe.DoesNotExistError)

	if not frappe.db.exists(reference_doctype, reference_docname):
		frappe.throw(
			_("Reference document {0} {1} does not exist.").format(reference_doctype, reference_docname),
			frappe.DoesNotExistError,
		)

	if not frappe.get_doc(reference_doctype, reference_docname).has_permission("read"):
		frappe.throw(
			_("Not permitted to access reference document {0} {1}.").format(
				reference_doctype, reference_docname
			),
			frappe.PermissionError,
		)


def _validate_send_scope(reference_doctype: str | None, reference_docname: str | None) -> None:
	"""A send is authorised by its reference document; without one, by WhatsApp Message create.

	Otherwise any logged-in user could send from the business number by omitting the reference.
	"""
	if reference_doctype and reference_docname:
		_validate_reference(reference_doctype, reference_docname)
	else:
		frappe.has_permission("WA Message", "create", throw=True)


def _conversation_order(message: dict) -> tuple:
	"""Oldest first, null-safe.

	The leading flag groups nulls: substituting "" for a missing `creation` would compare
	`str` to `datetime` and raise. `name` breaks same-second ties across references.
	"""
	creation = message.get("creation")
	return (creation is not None, creation or "", message.get("name") or "")


def _fold_reactions(messages: list[dict]) -> list[dict]:
	"""Fold reaction rows onto the message they target and drop the rows themselves.

	Each participant keeps one reaction per message, so the latest per (target, direction)
	wins. A row is a reaction when `reaction` is non-null, not when it is truthy: a
	retraction arrives as the same row with an *empty* emoji and removes what it retracts,
	while a non-reaction message stores NULL.
	"""
	reactions_by_target: dict[str, dict[str, str]] = {}
	folded = []

	for message in sorted(messages, key=_conversation_order):
		if message.get("reaction") is None or not message.get("context_message_id"):
			folded.append(message)
			continue

		target = reactions_by_target.setdefault(message["context_message_id"], {})
		if message["reaction"]:
			target[message["direction"]] = message["reaction"]
		else:
			target.pop(message["direction"], None)

	for message in folded:
		target = reactions_by_target.get(message.get("message_id"), {})
		message["reactions"] = [
			{"emoji": emoji, "direction": direction} for direction, emoji in target.items()
		]

	return folded


def _render_templates(messages: list[dict]) -> None:
	"""Resolve each template message's header, body, footer and buttons for display."""
	for message in messages:
		template_name = message.get("whatsapp_template")
		if not message.get("is_template") or not template_name:
			continue
		if not frappe.db.exists("WA Template", template_name):
			continue

		template = frappe.get_cached_doc("WA Template", template_name)
		message["template_name"] = template.template_name
		message["template"] = parse_template_parameters(
			template.message, _parsed_parameters(message.get("template_body_parameters"))
		)
		message["header"] = parse_template_parameters(
			template.header_text, _parsed_parameters(message.get("template_header_parameters"))
		)
		message["footer"] = template.footer
		message["buttons"] = [button_view(button) for button in (template.buttons or [])]


def _describe_flows(messages: list[dict]) -> None:
	"""Name each message's Flow, and turn each Flow response into labelled answers.

	The stored response never leaves the server: sensitive values are masked here.
	"""
	flows = _flows_by_name({message["flow"] for message in messages if message.get("flow")})
	for message in messages:
		flow = flows.get(message.get("flow"))
		if flow:
			message["flow_name"] = flow.flow_name
		response = message.pop("flow_response", None)
		flow_template = message.pop("flow_template", None)
		sensitive = frappe.parse_json(message.pop("flow_sensitive_keys", None)) or []
		if response is not None:
			outline = response_outline(flow, flow_template)
			message["flow_answers"] = FlowAnswers(
				frappe.parse_json(response) or {}, outline, sensitive
			).rows()


def _flows_by_name(names: set[str]) -> dict:
	if not names:
		return {}
	flows = frappe.get_all(
		"WA Flow", filters={"name": ["in", list(names)]}, fields=["name", "flow_name", "outline"]
	)
	return {flow.name: flow for flow in flows}


def _parsed_parameters(stored: str | None):
	"""Decode a stored template parameter blob, tolerating empty or malformed values."""
	if not stored:
		return None
	try:
		return frappe.parse_json(stored)
	except ValueError:
		return None


def _resolve_replies(messages: list[dict]) -> None:
	"""Quote the replied-to message on each reply.

	Only reply-specific keys are set: a template message that is itself a reply keeps
	its own rendered `header` and `footer`.
	"""
	by_message_id = {m["message_id"]: m for m in messages if m.get("message_id")}
	by_name = {m["name"]: m for m in messages}

	for message in messages:
		# A Flow response matched by its token can arrive without a `context`.
		reply_to_message = message.pop("reply_to_message", None)
		replied = by_message_id.get(message.get("context_message_id")) or by_name.get(reply_to_message)
		if not replied:
			continue
		message["reply_message"] = (
			replied.get("template") if replied.get("is_template") else replied.get("message")
		)
		message["reply_to"] = replied["name"]
		message["reply_to_direction"] = replied["direction"]


def _attach_file_details(messages: list[dict]) -> None:
	"""Add the source File's name and size to media messages, in one batched query."""
	media_urls = list({m["media_url"] for m in messages if m.get("media_url")})
	if not media_urls:
		return

	files = frappe.get_all(
		"File",
		filters={"file_url": ["in", media_urls]},
		fields=["file_url", "file_name", "file_size"],
	)
	file_map = {f.file_url: f for f in files}

	for message in messages:
		file_info = file_map.get(message.get("media_url"))
		if file_info:
			message["file_name"] = file_info.file_name
			message["file_size"] = file_info.file_size


def _attach_senders(messages: list[dict]) -> None:
	"""Name the WA Profile that wrote each incoming message, in one batched query."""
	incoming = [m for m in messages if m["direction"] == "Incoming" and m.get("to")]
	if not incoming:
		return

	# reads past WA Profile permissions on purpose: the caller may already read these
	# messages, and a writer's name and number are part of reading who sent them
	profiles = frappe.get_all(
		"WA Profile",
		filters={"name": ["in", list({m["to"] for m in incoming})]},
		fields=["name", "profile_name", "phone_number"],
	)
	by_name = {p.name: p for p in profiles}

	for message in incoming:
		if profile := by_name.get(message["to"]):
			# a profile created without a WhatsApp name holds the number as its name
			has_name = profile.profile_name and profile.profile_name != profile.phone_number
			message["sender_name"] = profile.profile_name if has_name else ""
			message["sender_phone"] = profile.phone_number or ""


def _get_permitted_message(name: str) -> Document:
	"""Load a WhatsApp Message the session user may read, along with its reference doc."""
	if not frappe.db.exists("WA Message", name):
		frappe.throw(_("Referenced WhatsApp message does not exist."), frappe.DoesNotExistError)

	doc = frappe.get_doc("WA Message", name)
	if not doc.has_permission("read"):
		frappe.throw(_("Not permitted to access the referenced WhatsApp message."), frappe.PermissionError)

	if doc.reference_doctype and doc.reference_docname:
		_validate_reference(doc.reference_doctype, doc.reference_docname)

	return doc


def _acknowledged_message_id(target: Document, action: str) -> str:
	"""Return the target's WhatsApp `message_id`, throwing if Meta has not issued one yet.

	Thrown here because the send path degrades silently: with no `context_message_id` a
	reaction goes out as a text message of the bare emoji, and a reply loses its quote.
	"""
	if not target.message_id:
		frappe.throw(
			_("Cannot {0} message {1}: WhatsApp has not acknowledged it yet (status {2}).").format(
				action, target.name, target.status or _("Pending")
			)
		)

	return target.message_id


def _resolve_attachment(file_url: str) -> str:
	"""Resolve a client-supplied file URL to the File docname the send path expects.

	`WAMessage._send` resolves `attach` as a File docname, so a URL must be mapped.
	Copies share a `file_url`, so the oldest — the original upload — wins.
	"""
	file_docname = frappe.db.get_value(
		"File", {"file_url": file_url}, "name", order_by="creation asc, name asc"
	)
	if not file_docname:
		frappe.throw(
			_("No File found for attachment '{0}'.").format(file_url),
			frappe.DoesNotExistError,
		)

	return file_docname


def _resolve_conversation(
	to: str, reference_doctype: str | None, reference_docname: str | None, account: str | None
) -> str:
	if not to:
		frappe.throw(_("Recipient is required."))

	if frappe.db.exists("WA Profile", to):
		_validate_account(frappe.db.get_value("WA Profile", to, "whatsapp_account"), reference_doctype)
		return to

	serving = frappe.get_all("WA Account", filters=_serving_filters(reference_doctype), pluck="name")
	if profile := _linked_conversation(to, reference_doctype, reference_docname, serving):
		return profile

	if account:
		_validate_account(account, reference_doctype)
	elif len(serving) == 1:
		account = serving[0]
	elif not (account := _default_account(serving)):
		frappe.throw(_("Choose the WhatsApp number to send from."))

	profile = get_or_create_profile(to, account)
	if reference_doctype and reference_docname:
		_check_can_join(profile)
		link_profile(profile, reference_doctype, reference_docname)
	return profile


def _check_can_join(profile: str) -> None:
	"""A record shows every message of its linked conversations, so linking a number's
	conversation that is already on other records needs read access to one of them."""
	records = [
		link
		for link in frappe.get_all(
			"Dynamic Link",
			filters={"parenttype": "WA Profile", "parent": profile},
			fields=["link_doctype", "link_name"],
		)
		if frappe.db.exists(link.link_doctype, link.link_name)
	]
	if records and not any(
		frappe.has_permission(link.link_doctype, "read", link.link_name) for link in records
	):
		frappe.throw(
			_("This number is already in a WhatsApp conversation on a record you cannot open."),
			frappe.PermissionError,
		)


def _default_account(serving: list[str]) -> str | None:
	if not serving:
		return None
	return frappe.db.get_value("WA Account", {"name": ["in", serving], "is_default": 1})


def _serving_filters(reference_doctype: str | None) -> dict:
	filters = {"disabled": 0}
	if reference_doctype:
		filters["app"] = _sending_app(reference_doctype)
	return filters


def _sending_app(reference_doctype: str) -> str:
	"""An app that owns no account, such as frappe for ToDo, is served by the whatsapp app's accounts."""
	app = frappe.db.get_value("Module Def", frappe.get_meta(reference_doctype).module, "app_name")
	return app if app and frappe.db.exists("WA Account", {"app": app}) else "whatsapp"


def _validate_account(account: str, reference_doctype: str | None) -> None:
	if frappe.get_cached_value("WA Account", account, "disabled"):
		frappe.throw(_("WhatsApp account {0} is disabled.").format(account))
	if reference_doctype and frappe.get_cached_value("WA Account", account, "app") != _sending_app(
		reference_doctype
	):
		frappe.throw(
			_("WhatsApp account {0} belongs to another app and cannot send from {1}.").format(
				account, _(reference_doctype)
			)
		)


def _linked_conversation(
	to: str, reference_doctype: str | None, reference_docname: str | None, accounts: list[str]
) -> str | None:
	if not (reference_doctype and reference_docname and accounts):
		return None

	linked = _linked_profiles([(reference_doctype, reference_docname)])
	if not linked:
		return None

	profiles = frappe.get_all(
		"WA Profile",
		filters={
			"name": ["in", linked],
			"phone_number": normalize_phone(to),
			"whatsapp_account": ["in", accounts],
		},
		pluck="name",
	)
	if not profiles:
		return None

	latest = frappe.db.get_value("WA Message", {"to": ["in", profiles]}, "to", order_by="creation desc")
	return latest or profiles[0]


def _validate_template_account(template: str, profile: str) -> None:
	template_account = frappe.db.get_value("WA Template", template, "whatsapp_account")
	if template_account and template_account != frappe.db.get_value(
		"WA Profile", profile, "whatsapp_account"
	):
		frappe.throw(
			_("Template {0} belongs to another WhatsApp account than this conversation.").format(template)
		)


def _validate_template_is_approved(template_name: str) -> None:
	"""Throw unless the template is Approved.

	Meta will not render an unapproved template, so reject it here rather than let it
	become a Failed message — the endpoint takes any name, not just what a picker offered.
	"""
	status = frappe.db.get_value("WA Template", template_name, "status")
	if status != "Approved":
		frappe.throw(
			_("WhatsApp Template '{0}' is {1} and cannot be sent; only Approved templates can.").format(
				template_name, status or _("not approved")
			)
		)


def _validate_template_for_reference(template_name: str, reference_doctype: str | None) -> None:
	"""Enforce the "reference DocType drives all parameters" invariant.

	Variables resolve from one document of the template's bound reference_doctype, so
	sending from a different doctype (or none) cannot fill them. See DESIGN_DECISIONS.md.
	"""
	if not frappe.db.exists("WA Template", template_name):
		frappe.throw(
			_("WhatsApp Template '{0}' does not exist.").format(template_name),
			frappe.DoesNotExistError,
		)

	template = frappe.get_cached_doc("WA Template", template_name)
	if not template.get("template_variables"):
		return

	template_ref = template.get("reference_doctype")
	if not template_ref:
		frappe.throw(
			_(
				"Template '{0}' has unfilled variables but is not bound to a reference DocType, "
				"so variable values cannot be auto-filled."
			).format(template_name)
		)

	if template_ref != reference_doctype:
		frappe.throw(
			_("Template '{0}' resolves variables from {1}; cannot send from {2}.").format(
				template_name, template_ref, reference_doctype or _("no reference document")
			)
		)

	unmapped = [var.variable_name for var in template.get("template_variables") if not var.variable_field]
	if unmapped:
		frappe.throw(
			_(
				"Template '{0}' has variables without a mapped field: {1}. "
				"Set Variable Field on each Template Variable row before sending."
			).format(template_name, ", ".join(unmapped))
		)


def _submit(doc: Document, failure_summary: str) -> None:
	"""Submit an already-inserted message, recording any failure on the record itself.

	Re-raising would roll back the request, discarding the row and the log entry that
	explains it. The message_log is drained because `_send` throws: its message would
	otherwise reach the client as an error dialog on an HTTP 200, beside the Failed bubble.
	"""
	message_log_depth = len(frappe.get_message_log())
	try:
		doc.submit()
	except Exception as e:
		while len(frappe.get_message_log()) > message_log_depth:
			frappe.clear_last_message()

		log(
			"Error",
			"Message",
			f"{failure_summary}: {e}",
			account=doc.whatsapp_account,
			reference_doctype="WA Message",
			reference_docname=doc.name,
			traceback=frappe.get_traceback(),
		)
		if frappe.db.get_value("WA Message", doc.name, "status") != "Failed":
			frappe.db.set_value(
				"WA Message",
				doc.name,
				{"status": "Failed", "error_message": str(e)},
				update_modified=False,
			)
