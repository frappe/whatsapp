frappe.listview_settings["WA Account"] = {
	add_fields: ["disabled"],
	get_indicator(doc) {
		if (doc.disabled) return [__("Disabled"), "gray", "disabled,=,1"];
		return [__("Active"), "green", "disabled,=,0"];
	},
};
