// The WhatsApp accounts and templates come from Excom (sales_oms/whatsapp.py); without it the section is not shown.
frappe.ui.form.on("OMS Settings", {
	refresh(frm) {
		frm.toggle_display("whatsapp_section", false);
		frappe.call("sales_oms.whatsapp.get_choices").then(({ message }) => {
			frm.whatsapp_choices = message;
			frm.toggle_display("whatsapp_section", Boolean(message));
			if (message) set_choices(frm);
		});
	},
	whatsapp_account(frm) {
		frm.set_value({ whatsapp_order_template: "", whatsapp_ledger_template: "" });
		set_choices(frm);
	},
});

function set_choices(frm) {
	const all = frm.whatsapp_choices || {};
	const templates = all[frm.doc.whatsapp_account] || {};
	// What is saved stays visible, also when Meta has paused it since.
	const list = (field, names) => {
		const now = frm.doc[field];
		frm.set_df_property(field, "options", ["", ...new Set([...(names || []), ...(now ? [now] : [])])]);
	};
	list("whatsapp_account", Object.keys(all));
	list("whatsapp_order_template", templates.order);
	list("whatsapp_ledger_template", templates.ledger);
}
