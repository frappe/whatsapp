frappe.listview_settings["WA Account"] = {
	add_fields: ["disabled", "status"],
	get_indicator(doc) {
		if (doc.disabled) return [__("Disabled"), "gray", "disabled,=,1"];
		if (doc.status === "Disconnected")
			return [__("Disconnected"), "red", "status,=,Disconnected"];
		return [__("Active"), "green", "disabled,=,0"];
	},
	onload() {
		const { whatsapp_connect: result, whatsapp_account: account } =
			frappe.utils.get_query_params();
		if (!result) return;
		history.replaceState(null, "", location.pathname);
		frappe
			.xcall("whatsapp.whatsapp.oauth.get_connect_message", { result, account })
			.then(({ message, indicator }) =>
				frappe.msgprint({ title: __("Connect with Meta"), message, indicator })
			);
	},
};
