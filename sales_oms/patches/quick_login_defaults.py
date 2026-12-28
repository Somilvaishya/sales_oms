import frappe


def execute():
	"""A settings page saved before these fields existed holds no value for them."""
	for field, value in {"quick_login": 1, "pin_days": 7, "idle_minutes": 3}.items():
		if not frappe.db.exists("Singles", {"doctype": "OMS Settings", "field": field}):
			frappe.db.set_single_value("OMS Settings", field, value)
