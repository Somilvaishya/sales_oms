// The WhatsApp accounts and templates come from Excom (sales_oms/whatsapp.py); without it the section is not shown.
frappe.ui.form.on("OMS Settings", {
	setup(frm) {
		frm.set_query("cost_center", () => ({
			filters: { company: frm.doc.company, is_group: 0, disabled: 0 },
		}));
	},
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
	explain(frm, "whatsapp_order_template", "order");
	explain(frm, "whatsapp_ledger_template", "ledger");
}

// An empty list says why: which templates there are and what keeps each of them out.
function explain(frm, field, kind) {
	const all = frm.whatsapp_choices || {};
	const account = frm.doc.whatsapp_account;
	const mine = all[account];
	let text = "";
	if (!Object.keys(all).length) text = __("Excom has no active WhatsApp account.");
	else if (!account) text = __("Choose the WhatsApp Account first.");
	else if (!mine) text = __("This WhatsApp account is not active in Excom.");
	else if (!mine.total) text = __("Excom has no templates of this account. Open the WhatsApp Templates list and press Sync from Meta.");
	else if (!mine[kind].length) {
		const rows = mine.why[kind].slice(0, 10).map(([name, why]) => `${name}: ${why}`);
		if (mine.why[kind].length > 10) rows.push(__("and {0} more", [mine.why[kind].length - 10]));
		text = [__("No template fits:"), ...rows].join("\n");
	}
	frm.whatsapp_help ??= {};
	frm.whatsapp_help[field] ??= frappe.meta.get_docfield(frm.doctype, field, frm.docname).description || "";
	const reason = frappe.utils.escape_html(text).replaceAll("\n", "<br>");
	frm.set_df_property(field, "description", [reason && `<b>${reason}</b>`, frm.whatsapp_help[field]].filter(Boolean).join("<br>"));
}
