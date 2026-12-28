import frappe
from frappe import _
from frappe.contacts.doctype.address.address import get_address_display, get_default_address
from frappe.utils import cint, flt, formatdate, today

from sales_oms.api import same_user
from sales_oms.prints import to_pdf
from sales_oms.scope import my_customers

SPARE_ROWS = 8


def pending_lines(customer: str | None = None, include_drafts: int = 0, order: str | None = None):
	"""Lines of the open orders that still have something to deliver (one party or all),
	oldest order first. Their fully delivered lines come after all the pending ones."""
	filters = {
		"docstatus": ["in", [0, 1] if include_drafts else [1]],
		"status": ["not in", ["Closed", "Completed", "On Hold", "Cancelled"]],
	}
	if customer:
		# Whoever may open the customer may print its sheet, from Desk too. A user of the app
		# alone is held to their own customers by the hook in permissions.py.
		frappe.get_doc("Customer", customer).check_permission("read")
		filters["customer"] = customer
	else:
		mine = my_customers()
		if mine is not None:
			if not mine:
				return []
			filters["customer"] = ["in", list(mine)]
	if order:
		filters["name"] = order
	orders = frappe.get_list(
		"Sales Order",
		filters=filters,
		fields=["name", "customer", "customer_name", "transaction_date", "docstatus"],
		order_by="transaction_date, name",
		limit_page_length=0,
	)
	if not orders:
		return []
	by_name = {o.name: o for o in orders}
	rows = frappe.get_all(
		"Sales Order Item",
		filters={"parent": ["in", list(by_name)], "parenttype": "Sales Order"},
		fields=[
			"name as row",
			"parent",
			"idx",
			"item_code",
			"item_name",
			"uom",
			"qty",
			"delivered_qty",
			"oms_delivery_remarks",
		],
		limit_page_length=0,
	)
	for row in rows:
		row.pending = max(flt(row.qty - row.delivered_qty, 3), 0)
	waiting = {row.parent for row in rows if row.pending}

	lines = []
	for row in sorted(
		rows, key=lambda r: (not r.pending, by_name[r.parent].transaction_date, r.parent, r.idx)
	):
		if row.parent in waiting:
			order = by_name[row.parent]
			row.update(
				date=formatdate(order.transaction_date),
				docstatus=order.docstatus,
				customer=order.customer,
				customer_name=order.customer_name,
			)
			lines.append(row)
	return lines


def check_access(ptype: str = "read"):
	frappe.has_permission("Sales Order", ptype, throw=True)
	frappe.has_permission("Customer", "read", throw=True)


@frappe.whitelist()
def get_lines():
	"""Every party's pending lines for the app's screen; drafts included and marked."""
	same_user()
	check_access()
	return pending_lines(include_drafts=1)


def sheet(customer: str, lines: list):
	party = frappe.get_doc("Customer", customer)
	party.check_permission("read")
	address = party.customer_primary_address or get_default_address("Customer", party.name)
	return {"party": party, "address": get_address_display(address) if address else "", "lines": lines}


@frappe.whitelist()
def download(customer: str | None = None, include_drafts: int = 0, order: str | None = None):
	"""One sheet for an order or a party, or one sheet per party, each starting on a new page."""
	check_access("print")
	lines = pending_lines(customer, cint(include_drafts), order)
	if not lines:
		return frappe.respond_as_web_page(_("Nothing pending"), _("No pending orders."), http_status_code=200)

	by_party = {}
	for line in lines:
		by_party.setdefault(line.customer, []).append(line)
	sheets = [
		sheet(name, rows) for name, rows in sorted(by_party.items(), key=lambda kv: kv[1][0].customer_name)
	]

	html = frappe.render_template(
		"sales_oms/templates/pending_sheet.html",
		{"sheets": sheets, "spare": range(SPARE_ROWS), "printed_on": formatdate(today())},
	)
	frappe.local.response.filename = f"Pending {order or customer or 'all parties'}.pdf".replace("/", "-")
	frappe.local.response.filecontent = to_pdf(html)
	frappe.local.response.type = "pdf"
