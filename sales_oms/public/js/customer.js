frappe.ui.form.on("Customer", {
	refresh(frm) {
		if (frm.is_new()) return;
		show_contact_request(frm);
		const open_sheet = (include_drafts) =>
			window.open(
				`/api/method/sales_oms.pending.download?customer=${encodeURIComponent(frm.doc.name)}&include_drafts=${include_drafts}`
			);
		frm.add_custom_button(__("Submitted Orders"), () => open_sheet(0), __("Pending Sheet"));
		frm.add_custom_button(__("Including Drafts"), () => open_sheet(1), __("Pending Sheet"));
	},
});

// A mobile number proposed in the order app waits for accounts (sales_oms/contacts.py).
function show_contact_request(frm) {
	if (!["Accounts User", "Accounts Manager", "System Manager"].some((r) => frappe.user.has_role(r))) return;
	frappe.db
		.get_value("OMS Contact Request", { customer: frm.doc.name, status: "Waiting" }, ["name", "person", "mobile"])
		.then(({ message }) => {
			if (!message?.name) return;
			const text = frappe.utils.escape_html;
			frm.dashboard.set_headline(
				__("The sales person proposes a mobile number: {0}, {1}. It needs approval.", [text(message.person), text(message.mobile)]),
				"orange",
			);
			frm.add_custom_button(__("Check the number"), () => frappe.set_route("Form", "OMS Contact Request", message.name));
		});
}
