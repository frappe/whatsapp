# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# See license.txt

import json
import logging

import frappe
import requests

from whatsapp.whatsapp.api.meta_errors import describe_meta_error


class WhatsApp:
	def __init__(self, args):
		self.business_id = args.business_id
		self.app_id = args.app_id
		self.access_token = args.access_token
		self.phone_number_id = args.phone_number_id
		# a WA Settings saved only by code (default_account) has these fields empty, not missing
		self.base_url = args.get("base_url") or "https://graph.facebook.com"
		self.api_version = args.get("api_version") or "v23.0"
		self.account_name = getattr(args, "account_name", None)

	def _request(self, method, endpoint, **kwargs):
		url = f"{self.base_url}/{self.api_version}/{endpoint}"
		headers = {"Authorization": f"Bearer {self.access_token}"}
		if "files" not in kwargs:
			headers["Content-Type"] = "application/json"
		if "headers" in kwargs:
			headers.update(kwargs.pop("headers"))
		resp = requests.request(method, url, headers=headers, **kwargs)
		try:
			resp.raise_for_status()
		except requests.HTTPError:
			body = resp.text
			logging.getLogger("whatsapp").error(
				"Meta API error | status=%s url=%s body=%s", resp.status_code, url, body
			)
			error_msg = _extract_meta_error(body)
			self._log_api_error(method, url, kwargs.get("json"), resp)
			self._disconnect_on_expired_token(body)
			raise requests.HTTPError(error_msg)
		result = resp.json()
		self._log_api_success(method, url, kwargs.get("json"), result)
		return result

	def _log_api_error(self, method: str, url: str, payload: dict | None, resp: requests.Response) -> None:
		try:
			event_type = "API"
			if "message_templates" in url or "/templates" in url:
				event_type = "Template"
			elif "/messages" in url:
				event_type = "Message"

			import frappe

			from whatsapp.whatsapp.api.utils import log

			log(
				"Error",
				event_type,
				f"Meta API {method} {url.rsplit('/', 1)[-1][:60]} failed: HTTP {resp.status_code}",
				account=self.account_name,
				request_data=payload,
				response_data=resp.text[:5000],
			)
		except Exception:
			pass

	def _disconnect_on_expired_token(self, body: str) -> None:
		"""Meta answers 190 when the token expired or was revoked, so the account needs a reconnect."""
		try:
			code = json.loads(body)["error"]["code"]
		except (ValueError, KeyError, TypeError):
			return
		if code != 190 or not self.account_name:
			return

		def mark():
			# A reconnect may have saved a new token since this client was built; leave that one alone.
			stored = frappe.utils.password.get_decrypted_password(
				"WA Account", self.account_name, "access_token", raise_exception=False
			)
			if stored == self.access_token:
				frappe.db.set_value("WA Account", self.account_name, "status", "Disconnected")

		try:
			mark()
		except Exception:
			# A reconnect committed during the call makes this write fail (1020); the caller must still
			# get the Meta error, and the re-mark below runs in a fresh transaction.
			frappe.logger("whatsapp").exception(f"Could not mark WA Account {self.account_name} Disconnected")
		# The caller usually throws and the transaction rolls back, so mark it again after the rollback
		# and commit it. Queued from inside the rollback callbacks, the commit runs after all of them.
		frappe.db.after_rollback.add(
			lambda: frappe.db.after_rollback.add(lambda: (mark(), frappe.db.commit()))
		)

	def _log_api_success(self, method: str, url: str, payload: dict | None, result: dict) -> None:
		try:
			event_type = "API"
			if "message_templates" in url or "/templates" in url:
				event_type = "Template"
			elif "/messages" in url:
				event_type = "Message"

			from whatsapp.whatsapp.api.utils import log

			log(
				"Debug",
				event_type,
				f"Meta API {method} {url.rsplit('/', 1)[-1][:60]} succeeded",
				account=self.account_name,
				request_data=payload,
				response_data=result,
			)
		except Exception:
			pass

	def get_template(self, template_id):
		return self._request("GET", f"{template_id}")

	def get_template_list(self, filters=None):
		params = {}
		if filters:
			params.update(filters)
		return self._request("GET", f"{self.business_id}/message_templates", params=params)

	def create_template(self, data):
		return self._request("POST", f"{self.business_id}/message_templates", json=data)

	def update_template(self, template_id, data):
		return self._request("POST", f"{template_id}", json=data)

	def delete_template(self, template_id):
		return self._request("DELETE", f"{template_id}")

	def get_flows(self) -> list[dict]:
		flows, params = [], {}
		while True:
			result = self._request("GET", f"{self.business_id}/flows", params=params)
			flows.extend(result.get("data", []))
			paging = result.get("paging", {})
			if not paging.get("next"):
				return flows
			params = {"after": paging["cursors"]["after"]}

	def get_flow(self, flow_id: str) -> dict:
		fields = "id,name,status,categories,validation_errors,json_version,endpoint_uri,preview"
		return self._request("GET", flow_id, params={"fields": fields})

	def create_flow(
		self,
		name: str,
		categories: list[str],
		flow_json: str | None = None,
		clone_flow_id: str | None = None,
	) -> dict:
		optional = {"flow_json": flow_json, "clone_flow_id": clone_flow_id}
		payload = {"name": name, "categories": categories}
		payload.update({key: value for key, value in optional.items() if value})
		return self._request("POST", f"{self.business_id}/flows", json=payload)

	def delete_flow(self, flow_id: str) -> dict:
		return self._request("DELETE", flow_id)

	def get_flow_assets(self, flow_id: str) -> dict:
		return self._request("GET", f"{flow_id}/assets")

	def download_flow_json(self, download_url: str) -> str:
		# Meta's CDN URL is pre-signed, so the access token must not go with it.
		resp = requests.get(download_url, timeout=30)
		resp.raise_for_status()
		return resp.text

	def update_flow_json(self, flow_id: str, flow_json: str) -> dict:
		files = {
			"file": ("flow.json", flow_json, "application/json"),
			"name": (None, "flow.json"),
			"asset_type": (None, "FLOW_JSON"),
		}
		return self._request("POST", f"{flow_id}/assets", files=files)

	def publish_flow(self, flow_id: str) -> dict:
		return self._request("POST", f"{flow_id}/publish")

	def deprecate_flow(self, flow_id: str) -> dict:
		return self._request("POST", f"{flow_id}/deprecate")

	def get_subscribed_apps(self) -> dict:
		return self._request("GET", f"{self.business_id}/subscribed_apps")

	def subscribe_app(self) -> dict:
		return self._request("POST", f"{self.business_id}/subscribed_apps")

	def unsubscribe_app(self) -> dict:
		return self._request("DELETE", f"{self.business_id}/subscribed_apps")

	def send_message(self, payload):
		payload.setdefault("messaging_product", "whatsapp")
		return self._request("POST", f"{self.phone_number_id}/messages", json=payload)

	def mark_as_read(self, message_id: str) -> dict:
		payload = {
			"messaging_product": "whatsapp",
			"status": "read",
			"message_id": message_id,
		}
		return self._request("POST", f"{self.phone_number_id}/messages", json=payload)

	def block_user(self, user: str) -> dict:
		return self._request("POST", f"{self.phone_number_id}/block_users", json=_block_users_payload(user))

	def unblock_user(self, user: str) -> dict:
		return self._request("DELETE", f"{self.phone_number_id}/block_users", json=_block_users_payload(user))

	def upload_media(self, file_content: bytes, mime_type: str, file_name: str) -> dict:
		url = f"{self.base_url}/{self.api_version}/{self.phone_number_id}/media"
		headers = {"Authorization": f"Bearer {self.access_token}"}
		files = {
			"file": (file_name, file_content, mime_type),
			"type": (None, mime_type),
			"messaging_product": (None, "whatsapp"),
		}
		resp = requests.post(url, headers=headers, files=files)
		try:
			resp.raise_for_status()
		except requests.HTTPError:
			error_msg = _extract_meta_error(resp.text)
			self._log_api_error("POST", url, {"file": file_name, "type": mime_type}, resp)
			self._disconnect_on_expired_token(resp.text)
			raise requests.HTTPError(error_msg)
		result = resp.json()
		self._log_api_success("POST", url, {"file": file_name, "type": mime_type}, result)
		return result

	def upload_template_sample(self, file_content: bytes, mime_type: str, file_name: str) -> str:
		"""Upload a template header sample and return Meta's approval handle.

		This is the resumable upload on the app id. ``upload_media`` is a different
		call: it returns an id for sending a chat message, and Meta will not accept
		that id as ``example.header_handle`` when the template is created.
		"""
		if not self.app_id:
			raise requests.HTTPError("WhatsApp App ID is required to upload a template sample")

		session = self._request(
			"POST",
			f"{self.app_id}/uploads",
			params={
				"file_name": file_name,
				"file_length": len(file_content),
				"file_type": mime_type,
			},
		)
		session_id = session.get("id")
		if not session_id:
			raise requests.HTTPError("Meta did not return an upload session for the template sample")

		url = f"{self.base_url}/{self.api_version}/{session_id}"
		headers = {
			"Authorization": f"OAuth {self.access_token}",
			"file_offset": "0",
			"Content-Type": "application/octet-stream",
		}
		resp = requests.post(url, headers=headers, data=file_content)
		try:
			resp.raise_for_status()
		except requests.HTTPError:
			error_msg = _extract_meta_error(resp.text)
			self._log_api_error("POST", url, {"file": file_name, "type": mime_type}, resp)
			raise requests.HTTPError(error_msg)
		result = resp.json()
		handle = result.get("h")
		if not handle:
			raise requests.HTTPError("Meta did not return a template sample handle")
		self._log_api_success("POST", url, {"file": file_name, "type": mime_type}, {"h": handle})
		return handle


def _extract_meta_error(body: str) -> str:
	try:
		error = json.loads(body).get("error")
	except ValueError, AttributeError:
		return body
	return describe_meta_error(error) or body


def _block_users_payload(user: str) -> dict:
	return {"messaging_product": "whatsapp", "block_users": [{"user": user}]}
