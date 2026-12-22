import inspect
import json
import re
from typing import TypedDict, cast

import frappe

from whatsapp.whatsapp.api.meta_errors import describe_meta_error
from whatsapp.whatsapp.flows.template_button import flow_button_payload, flow_button_row

# Frappe before v16.66.0 has no rate_limit argument
NOT_RATE_LIMITED = (
	{"rate_limit": None} if "rate_limit" in inspect.signature(frappe.whitelist).parameters else {}
)

MIME_CONTENT_TYPE_MAP = {
	"image/": "image",
	"audio/": "audio",
	"video/": "video",
}

CONTENT_TYPE_MIME_MAP = {
	"image": "image/jpeg",
	"document": "application/pdf",
	"audio": "audio/mp4",
	"video": "video/mp4",
}

PLACEHOLDER_PATTERN = re.compile(r"\{\{\s*([^}]+?)\s*\}\}")


class TemplateVariableRow(TypedDict):
	variable_name: str
	variable_example: str
	variable_field: str


class ButtonRow(TypedDict):
	button_type: str
	button_text: str
	url: str
	phone_number: str


class NamedParam(TypedDict):
	param_name: str
	example: str


class CreateTemplatePayload(TypedDict):
	name: str
	language: str
	category: str
	components: list[dict]


class TemplateMessagePayload(TypedDict):
	messaging_product: str
	recipient_type: str
	to: str
	type: str
	template: dict


class ParsedTemplateDoc(TypedDict):
	template_name: str
	template_type: str
	language: str
	status: str
	header_type: str
	header_text: str
	header_media_handle: str
	message: str
	footer: str
	buttons: list[ButtonRow]
	template_variables: list[TemplateVariableRow]
	variable_format: str


def run_access_guards() -> None:
	"""Run the host's `whatsapp_access_guard` hooks; a guard throws to deny.

	This app has no role model of its own (issue #10), so a host that gates WhatsApp access
	by role has nowhere else to enforce it once its UI calls these endpoints directly. No
	arguments: the endpoints already permission-check the reference document per call.
	"""
	for method in frappe.get_hooks("whatsapp_access_guard"):
		frappe.get_attr(method)()


def get_managed_doctypes() -> list[str]:
	"""Append-to doctypes a host app creates records for itself, from its
	`whatsapp_managed_doctypes` hook. An account appending to one is the host's opt-in
	switch, so this app does not run it."""
	return frappe.get_hooks("whatsapp_managed_doctypes")


def get_template_variables(text: str) -> list[str]:
	if not text:
		return []
	return re.findall(r"\x7b\x7b\s*([^}]+)\s*\x7d\x7d", text)


def parse_template_parameters(string: str | None, parameters) -> str | None:
	"""Substitute `{{var}}` placeholders in `string` using `parameters`.

	Stored in three shapes: a dict substitutes `{{<key>}}` per entry, a list substitutes
	`{{1}}`, `{{2}}`, … by index, and a scalar (header storage, which holds Meta's single
	header variable) substitutes the first placeholder only.
	"""
	if not string or parameters is None:
		return string

	if isinstance(parameters, dict):
		return PLACEHOLDER_PATTERN.sub(
			lambda m: str(parameters[m.group(1)]) if m.group(1) in parameters else m.group(0),
			string,
		)

	if isinstance(parameters, list):

		def _replace_positional(match: re.Match) -> str:
			key = match.group(1)
			if key.isdigit():
				index = int(key) - 1
				if 0 <= index < len(parameters):
					return str(parameters[index])
			return match.group(0)

		return PLACEHOLDER_PATTERN.sub(_replace_positional, string)

	return PLACEHOLDER_PATTERN.sub(lambda _m: str(parameters), string, count=1)


def infer_content_type(mime_type: str | None) -> str:
	"""Map a MIME type to the render kind used by message UIs."""
	if not mime_type:
		return "text"
	for prefix, content_type in MIME_CONTENT_TYPE_MAP.items():
		if mime_type.lower().startswith(prefix):
			return content_type
	return "document"


def mime_type_for_content_type(content_type: str) -> str:
	"""Best-guess MIME type for a render kind, used as a pre-send display value."""
	return CONTENT_TYPE_MIME_MAP.get(content_type, "")


def humanize_error_message(raw: str | None) -> str | None:
	"""Reduce a stored WhatsApp error to its human-readable message.

	Handles a Meta send response (`{"error": {...}}`), a webhook errors array and an
	already-plain string, falling back to the original value when it can't be parsed.
	"""
	if not raw:
		return raw

	try:
		data = json.loads(raw)
	except (ValueError, TypeError):
		return raw

	if isinstance(data, list):
		data = data[0] if data else {}

	if isinstance(data, dict):
		return describe_meta_error(data.get("error", data)) or raw

	return raw


def _find_example(variables, var_name: str) -> str:
	for v in variables:
		if isinstance(v, dict):
			if v["variable_name"] == var_name:
				return v["variable_example"]
		else:
			if v.variable_name == var_name:
				return v.variable_example
	return var_name


def _build_example(variable_format: str, variables, var_names: list[str]) -> dict:
	is_positional = variable_format == "Positional"
	if is_positional:
		return {"body_text": [[_find_example(variables, v) for v in var_names]]}
	return {
		"body_text_named_params": [
			{"param_name": v, "example": _find_example(variables, v)} for v in var_names
		]
	}


def _build_header_example(variable_format: str, variables, var_names: list[str]) -> dict:
	is_positional = variable_format == "Positional"
	if is_positional:
		return {"header_text": [_find_example(variables, v) for v in var_names]}
	return {
		"header_text_named_params": [
			{"param_name": v, "example": _find_example(variables, v)} for v in var_names
		]
	}


def build_create_template_payload(doc) -> CreateTemplatePayload:
	variable_format = getattr(doc, "variable_format", None) or "Named"
	components = []

	# Text is the default header type, so a Text header with no text means the template has none
	if doc.header_type and (doc.header_type != "Text" or doc.header_text):
		header = {"type": "HEADER", "format": _to_meta(HEADER_TYPES, doc.header_type)}
		if doc.header_type == "Text" and doc.header_text:
			header["text"] = doc.header_text
			header_vars = get_template_variables(doc.header_text)
			if header_vars:
				header["example"] = _build_header_example(
					variable_format, doc.template_variables, header_vars
				)
		elif doc.header_type in MEDIA_HEADER_TYPES and doc.header_media_handle:
			header["example"] = {"header_handle": [doc.header_media_handle]}
		components.append(header)

	body = {"type": "BODY", "text": doc.message}
	body_vars = get_template_variables(doc.message)
	if body_vars:
		body["example"] = _build_example(variable_format, doc.template_variables, body_vars)
	components.append(body)

	if doc.footer:
		components.append({"type": "FOOTER", "text": doc.footer})

	if doc.buttons:
		buttons_payload = []
		for btn in doc.buttons:
			if btn.button_type == "Copy Code":
				continue
			if btn.button_type == "Flow":
				buttons_payload.append(flow_button_payload(btn))
				continue
			b = {"type": _to_meta(BUTTON_TYPES, btn.button_type), "text": btn.button_text}
			if btn.button_type == "URL":
				b["url"] = btn.url
			elif btn.button_type == "Phone Number":
				b["phone_number"] = btn.phone_number
			buttons_payload.append(b)
		if buttons_payload:
			components.append({"type": "BUTTONS", "buttons": buttons_payload})

	payload = {
		"name": doc.template_name,
		"language": doc.language,
		"category": _to_meta(TEMPLATE_TYPES, doc.template_type),
		"components": components,
	}

	if variable_format == "Named":
		payload["parameter_format"] = "named"

	return payload


def _resolve_examples(text: str, comp: dict) -> list[tuple[str, str]]:
	vars = get_template_variables(text)
	if not vars:
		return []

	example = comp.get("example", {}) or {}
	is_positional = all(v.isdigit() for v in vars)
	comp_type = comp.get("type", "").upper()

	if is_positional:
		if comp_type == "HEADER":
			examples_list = example.get("header_text", [])
		else:
			examples_list = example.get("body_text", [[]])[0] if example.get("body_text") else []
		return [(v, examples_list[i] if i < len(examples_list) else v) for i, v in enumerate(vars)]

	if comp_type == "HEADER":
		named = example.get("header_text_named_params", [])
	else:
		named = example.get("body_text_named_params", [])
	lookup = {np["param_name"]: np["example"] for np in named}
	return [(v, lookup.get(v, v)) for v in vars]


def normalize_template_status(api_status: str) -> str:
	"""Map a Meta Graph API template status (all-caps) to the capitalized local value."""
	return {
		"APPROVED": "Approved",
		"REJECTED": "Rejected",
		"PENDING": "Pending",
		"PENDING_DELETION": "Pending",
		"DELETED": "Deleted",
	}.get((api_status or "").upper(), "Pending")


# Meta spells its enums in all-caps; stored values follow the framework's Title Case
# convention. Spelled out rather than derived because .title() mangles URL and GIF.
TEMPLATE_TYPES = {
	"UTILITY": "Utility",
	"MARKETING": "Marketing",
	"AUTHENTICATION": "Authentication",
}
HEADER_TYPES = {
	"TEXT": "Text",
	"IMAGE": "Image",
	"DOCUMENT": "Document",
	"GIF": "GIF",
	"VIDEO": "Video",
}
BUTTON_TYPES = {
	"QUICK_REPLY": "Quick Reply",
	"COPY_CODE": "Copy Code",
	"URL": "URL",
	"VOICE_CALL": "Voice Call",
	"PHONE_NUMBER": "Phone Number",
	"FLOW": "Flow",
}

MEDIA_HEADER_TYPES = ("Image", "Document", "Video", "GIF")


def get_header_media_file(file_ref: str | None):
	"""File named by a WA Template header, whether the value is a File name or a URL."""
	if not file_ref:
		return None
	if frappe.db.exists("File", file_ref):
		return frappe.get_doc("File", file_ref)
	name = frappe.db.get_value("File", {"file_url": file_ref}, "name")
	if not name:
		return None
	return frappe.get_doc("File", name)


def _to_local(mapping: dict[str, str], api_value: str, default: str = "") -> str:
	return mapping.get((api_value or "").upper(), default)


def _to_meta(mapping: dict[str, str], local_value: str) -> str:
	for api_value, local in mapping.items():
		if local == local_value:
			return api_value
	return local_value


def parse_whatsapp_template_to_doc(data: dict) -> ParsedTemplateDoc:
	doc = {
		"template_name": data.get("name"),
		"template_type": _to_local(TEMPLATE_TYPES, data.get("category", ""), "Utility"),
		"language": data.get("language"),
		"status": normalize_template_status(data.get("status", "")),
	}

	header_type = ""
	header_text = ""
	header_media_handle = ""
	message = ""
	footer = ""
	buttons = []
	variable_rows = []

	for comp in data.get("components", []):
		comp_type = comp.get("type", "").upper()

		if comp_type == "HEADER":
			header_type = _to_local(HEADER_TYPES, comp.get("format", ""))
			if header_type == "Text":
				header_text = comp.get("text", "")
				variable_rows.extend(_resolve_examples(header_text, comp))
			elif header_type in MEDIA_HEADER_TYPES:
				example = comp.get("example", {}) or {}
				handles = example.get("header_handle", [])
				if handles:
					header_media_handle = handles[0]

		elif comp_type == "BODY":
			message = comp.get("text", "")
			variable_rows.extend(_resolve_examples(message, comp))

		elif comp_type == "FOOTER":
			footer = comp.get("text", "")

		elif comp_type == "BUTTONS":
			for btn in comp.get("buttons", []):
				if btn.get("type") == "FLOW":
					buttons.append(flow_button_row(btn))
					continue
				btn_url = btn.get("url", "")
				buttons.append(
					{
						"button_type": _to_local(BUTTON_TYPES, btn.get("type", "")),
						"button_text": btn.get("text"),
						"url": btn_url,
						"phone_number": btn.get("phone_number", ""),
					}
				)
				if btn.get("type") == "URL" and btn_url:
					url_vars = get_template_variables(btn_url)
					for var in url_vars:
						variable_rows.append((var, ""))

	doc["header_type"] = header_type
	doc["header_text"] = header_text
	doc["header_media_handle"] = header_media_handle
	doc["message"] = message
	doc["footer"] = footer
	doc["buttons"] = buttons

	variable_format = "Named"
	if variable_rows:
		all_digit = all(v[0].isdigit() for v in variable_rows)
		if all_digit:
			variable_format = "Positional"
	doc["variable_format"] = variable_format

	seen = set()
	unique_vars = []
	for name, example in variable_rows:
		if name not in seen:
			seen.add(name)
			unique_vars.append((name, example))

	doc["template_variables"] = [
		{"variable_name": name, "variable_example": example, "variable_field": ""}
		for name, example in unique_vars
	]

	return cast(ParsedTemplateDoc, doc)


def build_template_message_payload(
	to: str,
	template_doc,
	body_parameters: dict[str, str] | None = None,
	header_parameters: str | dict | None = None,
	button_components: list[dict] | None = None,
) -> TemplateMessagePayload:
	payload = {
		"messaging_product": "whatsapp",
		"recipient_type": "individual",
		"to": to,
		"type": "template",
		"template": {
			"name": template_doc.template_name,
			"language": {"code": template_doc.language},
		},
	}

	components = []

	if header_parameters is not None and template_doc.header_type:
		if isinstance(header_parameters, str):
			header_parameters = json.loads(header_parameters)

		if template_doc.header_type == "Text":
			header_vars = get_template_variables(template_doc.header_text)
			param_name = header_vars[0] if header_vars else "1"
			components.append(
				{
					"type": "header",
					"parameters": [
						{
							"type": "text",
							"parameter_name": param_name,
							"text": str(header_parameters),
						}
					],
				}
			)
		else:
			media_type = _to_meta(HEADER_TYPES, template_doc.header_type).lower()
			params = {"id": header_parameters["id"]} if isinstance(header_parameters, dict) else {}
			if (
				media_type == "document"
				and isinstance(header_parameters, dict)
				and "filename" in header_parameters
			):
				params["filename"] = header_parameters["filename"]
			components.append(
				{
					"type": "header",
					"parameters": [{"type": media_type, media_type: params}],
				}
			)

	if body_parameters:
		components.append(
			{
				"type": "body",
				"parameters": [
					{"type": "text", "parameter_name": name, "text": value}
					for name, value in body_parameters.items()
				],
			}
		)

	components += button_components or []

	if components:
		payload["template"]["components"] = components

	return cast(TemplateMessagePayload, payload)


def build_text_message_payload(
	to: str,
	text: str,
	preview_url: bool = False,
) -> dict:
	return {
		"messaging_product": "whatsapp",
		"recipient_type": "individual",
		"to": to,
		"type": "text",
		"text": {"preview_url": preview_url, "body": text},
	}


def build_reaction_message_payload(
	to: str,
	message_id: str,
	emoji: str | None = None,
) -> dict:
	payload = {
		"messaging_product": "whatsapp",
		"recipient_type": "individual",
		"to": to,
		"type": "reaction",
		"reaction": {"message_id": message_id},
	}
	if emoji:
		payload["reaction"]["emoji"] = emoji
	return payload


def build_interactive_buttons_payload(
	to: str,
	body_text: str,
	buttons: list[dict],
	footer: str | None = None,
) -> dict:
	payload = {
		"messaging_product": "whatsapp",
		"recipient_type": "individual",
		"to": to,
		"type": "interactive",
		"interactive": {
			"type": "button",
			"body": {"text": body_text},
			"action": {
				"buttons": [{"type": "reply", "reply": {"id": b["id"], "title": b["title"]}} for b in buttons]
			},
		},
	}
	if footer:
		payload["interactive"]["footer"] = {"text": footer}
	return payload


def build_interactive_list_payload(
	to: str,
	body_text: str,
	items: list[dict],
	button_text: str = "Options",
	footer: str | None = None,
	header_text: str | None = None,
) -> dict:
	payload = {
		"messaging_product": "whatsapp",
		"recipient_type": "individual",
		"to": to,
		"type": "interactive",
		"interactive": {
			"type": "list",
			"body": {"text": body_text},
			"action": {
				"button": button_text,
				"sections": [
					{
						"title": "Options",
						"rows": [
							{
								"id": i["id"],
								"title": i["title"],
								"description": i.get("description", ""),
							}
							for i in items
						],
					}
				],
			},
		},
	}
	if footer:
		payload["interactive"]["footer"] = {"text": footer}
	if header_text:
		payload["interactive"]["header"] = {"type": "text", "text": header_text}
	return payload


def build_media_message_payload(
	to: str,
	media_id: str,
	mime_type: str,
	caption: str | None = None,
	file_name: str | None = None,
) -> dict:
	if mime_type.startswith("image/"):
		media_type = "image"
	elif mime_type.startswith("video/"):
		media_type = "video"
	elif mime_type.startswith("audio/"):
		media_type = "audio"
	else:
		media_type = "document"

	payload = {
		"messaging_product": "whatsapp",
		"recipient_type": "individual",
		"to": to,
		"type": media_type,
	}

	media_obj = {"id": media_id}
	if caption:
		media_obj["caption"] = caption
	if media_type == "document" and file_name:
		media_obj["filename"] = file_name

	payload[media_type] = media_obj
	return payload


@frappe.whitelist()
def get_logs(
	event_type: str | None = None,
	level: str | None = None,
	account: str | None = None,
	limit: int = 100,
) -> list[dict]:
	frappe.has_permission("WA Log", "read", throw=True)

	filters = {}
	if event_type:
		filters["event_type"] = event_type
	if level:
		filters["level"] = level
	if account:
		filters["account"] = account
	return frappe.get_all(
		"WA Log",
		filters=filters or None,
		fields=[
			"name",
			"level",
			"event_type",
			"message",
			"account",
			"timestamp",
			"reference_doctype",
			"reference_docname",
		],
		order_by="creation desc",
		limit=limit,
	)


def log(
	level: str,
	event_type: str,
	message: str,
	*,
	account: str | None = None,
	reference_doctype: str | None = None,
	reference_docname: str | None = None,
	request_data: str | dict | None = None,
	response_data: str | dict | None = None,
	traceback: str | None = None,
) -> str | None:
	try:
		if isinstance(request_data, dict):
			request_data = frappe.as_json(request_data)
		if isinstance(response_data, dict):
			response_data = frappe.as_json(response_data)
		doc = frappe.get_doc(
			{
				"doctype": "WA Log",
				"level": level,
				"event_type": event_type,
				"message": message,
				"account": account,
				"reference_doctype": reference_doctype,
				"reference_docname": reference_docname,
				"request_data": request_data,
				"response_data": response_data,
				"traceback": traceback or frappe.get_traceback() if level == "Error" else None,
				"timestamp": frappe.utils.now_datetime(),
			}
		)
		doc.flags.ignore_permissions = True
		doc.insert()
		return doc.name
	except Exception:
		frappe.logger("whatsapp").error("Failed to create WhatsApp Log entry", exc_info=True)
		return None
