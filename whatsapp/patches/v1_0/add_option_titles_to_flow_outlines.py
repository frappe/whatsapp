import json

import frappe

from whatsapp.whatsapp.flows.outline import FlowOutline


def execute():
	for flow in frappe.get_all("WA Flow", filters={"flow_json": ["is", "set"]}, fields=["name", "flow_json"]):
		try:
			outline = FlowOutline.from_flow_json(flow.flow_json).as_dict()
		except ValueError:
			continue
		frappe.db.set_value("WA Flow", flow.name, "outline", json.dumps(outline), update_modified=False)
