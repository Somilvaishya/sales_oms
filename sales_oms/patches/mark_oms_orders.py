import frappe

from sales_oms.install import setup_fields


def execute():
	"""Orders made before the "This order is from OMS" box was added."""
	setup_fields()
	frappe.db.set_value(
		"Sales Order", {"oms_client_uuid": ["is", "set"]}, "oms_order", 1, update_modified=False
	)
