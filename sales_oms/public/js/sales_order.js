// The discount given in the order app waits for an accountant (sales_oms/discount.py).
frappe.ui.form.on("Sales Order", {
	refresh(frm) {
		if (frm.doc.docstatus !== 0 || frm.doc.oms_discount_status !== "Pending Approval") return;
		const rows = frm.doc.items.filter((d) => d.oms_discount);
		const list = rows.map((d) => `${frappe.utils.escape_html(d.item_name)}: ${flt(d.oms_discount)}%`).join(", ");
		frm.dashboard.set_headline(__("The sales person gave a discount: {0}. It needs approval.", [list]), "orange");
		if (!["Accounts User", "Accounts Manager", "System Manager"].some((r) => frappe.user.has_role(r))) return;

		const decide = (approve) => {
			if (frm.is_dirty()) return frappe.msgprint(__("Save your changes first."));
			frappe
				.call({ method: "sales_oms.discount.decide", args: { name: frm.doc.name, approve }, freeze: true })
				.then(() => frm.reload_doc());
		};
		frm.add_custom_button(__("Approve"), () => decide(1), __("Discount"));
		frm.add_custom_button(
			__("Reject"),
			() => frappe.confirm(__("Take the sales person's discount off this order?"), () => decide(0)),
			__("Discount"),
		);
		frm.page.set_inner_btn_group_as_primary(__("Discount"));
	},
});
