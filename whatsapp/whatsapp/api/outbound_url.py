import ipaddress
import socket
from urllib.parse import urlparse

import frappe
from frappe import _
from urllib3.exceptions import LocationParseError
from urllib3.util import parse_url

# Meta's API host, the WA Settings default: accepted without a lookup.
META_API_HOST = "graph.facebook.com"
NAT64 = ipaddress.ip_network("64:ff9b::/96")
# IPv4-compatible and IPv4-translated forms, which no public host uses.
REFUSED_V6 = (ipaddress.ip_network("::/96"), ipaddress.ip_network("::ffff:0:0:0/96"))


def validate_outbound_url(url: str, label: str) -> None:
	"""Throw unless `url` is https and its host resolves only to public addresses."""
	host = get_host(url, label)
	if host == META_API_HOST:
		return
	addresses = resolve(host)
	if not addresses or not all(is_public(address) for address in addresses):
		frappe.throw(_("{0} must point to a public host").format(label))


def validate_api_url(url: str, label: str) -> None:
	"""The WhatsApp API URL. Only a test site may point it at a local mock of Meta, with
	`whatsapp_allow_local_api_url` in its site config, which the desk cannot write."""
	if frappe.conf.get("whatsapp_allow_local_api_url"):
		return
	validate_outbound_url(url, label)


def get_host(url: str, label: str) -> str:
	"""The host requests connects to. A URL that two parsers read differently is refused."""
	try:
		parsed = parse_url(url or "")
	except LocationParseError:
		parsed = None
	if not parsed or parsed.scheme != "https" or not parsed.host:
		frappe.throw(_("{0} must be an https URL").format(label))
	host = parsed.host.strip("[]").lower()
	if "\\" in url or parsed.auth or urlparse(url).hostname != host:
		frappe.throw(_("{0} must be a plain https URL, with no user name or backslash").format(label))
	return host


def resolve(hostname: str) -> list[str]:
	try:
		return [record[4][0] for record in socket.getaddrinfo(hostname, 443)]
	except (socket.gaierror, UnicodeError):
		frappe.throw(_("Cannot find the host {0}").format(hostname))


def is_public(address: str) -> bool:
	# an IPv6 address can carry a zone, such as fe80::1%eth0
	ip = ipaddress.ip_address(address.split("%")[0])
	if ip.version == 6:
		if ip.ipv4_mapped:
			ip = ip.ipv4_mapped
		elif ip in NAT64:
			ip = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
		elif any(ip in network for network in REFUSED_V6):
			return False
	return ip.is_global and not ip.is_multicast
