import frappe
from frappe import _

from sales_oms import discount
from sales_oms.permissions import app_only


def sales_order_before_insert(doc, method=None):
	"""Amending copies the app's order id, which must be unique. The id moves to the
	amendment, so the tablet goes on seeing the order that is now live."""
	if doc.amended_from and doc.get("oms_client_uuid"):
		frappe.db.set_value("Sales Order", doc.amended_from, "oms_client_uuid", None, update_modified=False)


def sales_order_validate(doc, method=None):
	"""An app user may save drafts, but only as the app does it: through the general API they could set a rate."""
	if not doc.flags.from_oms and app_only(frappe.session.user):
		frappe.throw(_("Change this order in the order app."), frappe.PermissionError)
	discount.validate(doc)


def sales_order_before_submit(doc, method=None):
	"""The app saves a line at rate 0 when the price list has no price for it.
	Accounts must fill it in before the order can be submitted."""
	discount.before_submit(doc)
	if not doc.get("oms_client_uuid"):
		return
	missing = [
		_("Row {0}: {1}").format(row.idx, row.item_code)
		for row in doc.items
		if not row.rate and not row.is_free_item
	]
	if missing:
		frappe.throw("<br>".join(missing), title=_("Enter the rate before submitting"))


def delivery_note_before_insert(doc, method=None):
	"""ERPNext drops the order's Cost Center when it makes a Delivery Note, and the cost of the goods would land
	in the company's default one. Rows of an app order get it back; one that was chosen stays."""
	usual = frappe.get_cached_value("Company", doc.company, "cost_center")
	for row in doc.items:
		if not row.get("so_detail") or (row.cost_center and row.cost_center != usual):
			continue
		if frappe.get_cached_value("Sales Order", row.against_sales_order, "oms_order"):
			ordered = frappe.db.get_value("Sales Order Item", row.so_detail, "cost_center")
			row.cost_center = ordered or row.cost_center
