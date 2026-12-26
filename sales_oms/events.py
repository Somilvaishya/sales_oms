import frappe
from frappe import _


def sales_order_before_insert(doc, method=None):
	"""Amending copies the app's order id, which must be unique. The id moves to the
	amendment, so the tablet goes on seeing the order that is now live."""
	if doc.amended_from and doc.get("oms_client_uuid"):
		frappe.db.set_value("Sales Order", doc.amended_from, "oms_client_uuid", None, update_modified=False)


def sales_order_before_submit(doc, method=None):
	"""The app saves a line at rate 0 when the price list has no price for it.
	Accounts must fill it in before the order can be submitted."""
	if not doc.get("oms_client_uuid"):
		return
	missing = [
		_("Row {0}: {1}").format(row.idx, row.item_code)
		for row in doc.items
		if not row.rate and not row.is_free_item
	]
	if missing:
		frappe.throw("<br>".join(missing), title=_("Enter the rate before submitting"))
