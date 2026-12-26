frappe.ui.form.on("Customer", {
	refresh(frm) {
		if (frm.is_new()) return;
		const open_sheet = (include_drafts) =>
			window.open(
				`/api/method/sales_oms.pending.download?customer=${encodeURIComponent(frm.doc.name)}&include_drafts=${include_drafts}`
			);
		frm.add_custom_button(__("Submitted Orders"), () => open_sheet(0), __("Pending Sheet"));
		frm.add_custom_button(__("Including Drafts"), () => open_sheet(1), __("Pending Sheet"));
	},
});
