import frappe


def sales_order_before_insert(doc, method=None):
	"""Amending copies the app's order id, which must be unique. The id moves to the
	amendment, so the tablet goes on seeing the order that is now live."""
	if doc.amended_from and doc.get("oms_client_uuid"):
		frappe.db.set_value("Sales Order", doc.amended_from, "oms_client_uuid", None, update_modified=False)
