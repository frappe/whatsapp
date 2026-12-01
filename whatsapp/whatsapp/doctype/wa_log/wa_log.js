// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on("WA Log", {
	refresh(frm) {
		frm.disable_save();
		if (frm.doc.reference_doctype && frm.doc.reference_docname) {
			frm.add_custom_button(__("Open reference document"), () => {
				frappe.set_route("Form", frm.doc.reference_doctype, frm.doc.reference_docname);
			});
		}
	},
});
