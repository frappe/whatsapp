import ipaddress
import socket
from urllib.parse import urlparse

import frappe
from frappe import _

# Meta's API host, the WA Settings default: accepted without a lookup.
META_API_HOST = "graph.facebook.com"


def validate_outbound_url(url: str, label: str) -> None:
	"""Throw unless `url` is https and its host resolves only to public addresses."""
	parsed = urlparse(url)
	if parsed.scheme != "https" or not parsed.hostname:
		frappe.throw(_("{0} must be an https URL").format(label))
	if parsed.hostname == META_API_HOST:
		return
	addresses = resolve(parsed.hostname)
	if not addresses or not all(is_public(address) for address in addresses):
		frappe.throw(_("{0} must point to a public host").format(label))


def resolve(hostname: str) -> list[str]:
	try:
		return [record[4][0] for record in socket.getaddrinfo(hostname, 443)]
	except socket.gaierror:
		frappe.throw(_("Cannot find the host {0}").format(hostname))


def is_public(address: str) -> bool:
	# an IPv6 address can carry a zone, such as fe80::1%eth0
	ip = ipaddress.ip_address(address.split("%")[0])
	if ip.version == 6 and ip.ipv4_mapped:
		ip = ip.ipv4_mapped
	return ip.is_global and not ip.is_multicast
