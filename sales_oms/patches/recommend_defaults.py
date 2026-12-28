import frappe

DEFAULTS = {
	"recommend": 1,
	"recent_months": 3,
	"history_years": 2,
	"weigh_party": "High",
	"weigh_stock": "Medium",
	"weigh_sellers": "Low",
}


def execute():
	"""A settings page saved before these fields existed holds no value for them."""
	for field, value in DEFAULTS.items():
		if not frappe.db.exists("Singles", {"doctype": "OMS Settings", "field": field}):
			frappe.db.set_single_value("OMS Settings", field, value)
