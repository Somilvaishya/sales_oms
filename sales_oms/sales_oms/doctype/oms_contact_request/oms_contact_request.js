// A mobile number a sales person proposes for a party (sales_oms/contacts.py).
frappe.ui.form.on("OMS Contact Request", {
	refresh(frm) {
		const waiting = frm.doc.status === "Waiting";
		for (const field of ["person", "designation", "mobile"]) frm.set_df_property(field, "read_only", waiting ? 0 : 1);
		if (!waiting) return;
		frappe.call({ method: "sales_oms.contacts.for_accounts", args: { name: frm.doc.name } }).then(({ message }) => {
			if (!message) return;
			const text = frappe.utils.escape_html;
			const others = message.others.map((c) => text(c)).join(", ");
			if (others) frm.dashboard.set_headline(__("This number already belongs to: {0}", [others]), "red");
			if (!message.may_decide) return;
			frm.add_custom_button(__("Reject"), () => reject(frm));
			frm.add_custom_button(__("Approve"), () => approve(frm, message)).addClass("btn-primary");
		});
	},
});

function decide(frm, args) {
	return frappe
		.call({ method: "sales_oms.contacts.decide", args: { name: frm.doc.name, ...args }, freeze: true })
		.then(() => frm.reload_doc());
}

function approve(frm, { without_number, others }) {
	if (frm.is_dirty()) return frappe.msgprint(__("Save your changes first."));
	const text = frappe.utils.escape_html;
	const fields = [
		{
			fieldtype: "HTML",
			options: `<p><b>${text(frm.doc.person)}</b><br><span style="font-size: 20px">${text(frm.doc.mobile)}</span></p>${
				others.length ? `<p class="text-danger">${__("This number already belongs to: {0}", [others.map((c) => text(c)).join(", ")])}</p>` : ""
			}`,
		},
	];
	if (without_number.length)
		fields.push({
			fieldname: "contact",
			fieldtype: "Select",
			label: __("Add the number to"),
			options: [{ value: "", label: __("A new contact") }, ...without_number.map((c) => ({ value: c.name, label: c.label }))],
			description: __("Contacts of this customer that have no number."),
		});
	const dialog = new frappe.ui.Dialog({
		title: __("Approve this number?"),
		fields,
		primary_action_label: __("Approve"),
		primary_action(values) {
			dialog.hide();
			decide(frm, { approve: 1, mobile: frm.doc.mobile, contact: values.contact || "" });
		},
	});
	dialog.show();
}

function reject(frm) {
	frappe.prompt(
		{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason, shown to the sales person"), reqd: 1 },
		({ reason }) => decide(frm, { approve: 0, reason }),
		__("Reject"),
		__("Reject"),
	);
}
