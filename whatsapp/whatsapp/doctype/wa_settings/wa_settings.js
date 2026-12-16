// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on("WA Settings", {
	refresh(frm) {
		const refused = __("Incoming messages are refused until the Webhook Secret is set.");
		frm.set_intro(frm.doc.webhook_secret ? "" : refused, "orange");
	},
});
