frappe.listview_settings["OMS Contact Request"] = {
	filters: [["status", "=", "Waiting"]],
	get_indicator: (doc) => [
		__(doc.status),
		{ Waiting: "orange", Approved: "green", Rejected: "red", Withdrawn: "gray" }[doc.status],
		`status,=,${doc.status}`,
	],
};
