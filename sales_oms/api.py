import json
import math
import re
from urllib.parse import unquote

import frappe
from erpnext.controllers.accounts_controller import get_taxes_and_charges
from frappe import _
from frappe.query_builder import Case
from frappe.query_builder.functions import Count, Max
from frappe.utils import add_years, cint, flt, getdate, now, today

from sales_oms import discount
from sales_oms.install import ROLE
from sales_oms.scope import check_customer, my_customers

MAX_LINES = 500
MAX_QTY = 1_000_000
MAX_REMARKS = 500
USUAL_YEARS = 2
USUAL_ITEMS = 20
UUID = re.compile(r"[A-Za-z0-9-]{8,64}")


class OtherUser(frappe.AuthenticationError):
	"""Answers 401 like its parent, but Frappe does not end the session: the one who is logged in stays so."""


def guard():
	same_user()
	frappe.only_for((ROLE, "System Manager"))


def same_user():
	"""On a shared tablet a page can be open for one user while another has logged in since, in another tab.
	The app says whose page it is, so that one user's order is never saved as another's."""
	page_user = frappe.get_request_header("X-OMS-User") if getattr(frappe.local, "request", None) else None
	if page_user and unquote(page_user) != frappe.session.user:
		frappe.throw(_("Another user has logged in on this tablet."), OtherUser)


def settings():
	doc = frappe.get_cached_doc("OMS Settings")
	if not doc.company:
		frappe.throw(_("Set the Company in OMS Settings."))
	return doc


def has_print_uom() -> bool:
	"""Business Needed Solutions gives an Item its Print UOM, say Carton: the unit it is ordered in first.
	Without that app, or for an item without one, it is the item's Default Unit of Measure."""
	return "business_needed_solutions" in frappe.get_installed_apps() and frappe.get_meta("Item").has_field(
		"custom_print_uom"
	)


@frappe.whitelist()
def get_items(since: str | None = None, settings_stamp: str | None = None):
	"""Items listed in OMS Settings. With `since`, only the changed ones; `codes` is always
	the full list so the tablet can drop items that were removed or disabled."""
	guard()
	conf = settings()
	print_uom = has_print_uom()
	# Changes with the source of the units too, so that tablets fetch every item again.
	stamp = f"{conf.modified} {'print' if print_uom else 'stock'} unit"
	server_time = now()
	if settings_stamp != stamp:
		since = None

	sync_seconds = max(5, cint(conf.sync_seconds) or 10)
	listed = [row.item_code for row in conf.items]
	if not listed:
		return {
			"sync_seconds": sync_seconds,
			"items": [],
			"codes": [],
			"server_time": server_time,
			"settings_stamp": stamp,
			"full": True,
		}

	items = frappe.get_all(
		"Item",
		filters={"name": ["in", listed], "disabled": 0, "is_sales_item": 1, "has_variants": 0},
		fields=["name", "item_name", "item_group", "image", "stock_uom", "modified"]
		+ (["custom_print_uom"] if print_uom else []),
		limit_page_length=0,
	)
	codes = [i.name for i in items]
	changed = [i for i in items if not since or str(i.modified) > since]

	uoms = {}
	if changed:
		for d in frappe.get_all(
			"UOM Conversion Detail",
			filters={"parenttype": "Item", "parent": ["in", [i.name for i in changed]]},
			fields=["parent", "uom", "conversion_factor"],
			order_by="idx",
			limit_page_length=0,
		):
			uoms.setdefault(d.parent, {})[d.uom] = flt(d.conversion_factor)

	out = []
	for i in changed:
		factors = uoms.get(i.name, {})
		factors.setdefault(i.stock_uom, 1.0)
		default = i.get("custom_print_uom")
		out.append(
			{
				"code": i.name,
				"name": i.item_name,
				"group": i.item_group,
				"image": i.image or "",
				"stock_uom": i.stock_uom,
				"default_uom": default if default in factors else i.stock_uom,
				"uoms": factors,
			}
		)
	return {
		"sync_seconds": sync_seconds,
		"items": out,
		"codes": codes,
		"server_time": server_time,
		"settings_stamp": stamp,
		"full": not since,
	}


@frappe.whitelist()
def get_customers():
	"""The user's own parties; the tablet keeps them to search without a connection."""
	guard()
	filters = {"disabled": 0}
	mine = my_customers()
	if mine is not None:
		if not mine:
			return []
		filters["name"] = ["in", list(mine)]
	return frappe.get_list(
		"Customer",
		filters=filters,
		fields=["name", "customer_name", "territory"],
		order_by="customer_name",
		limit_page_length=0,
	)


@frappe.whitelist()
def get_usual_items():
	"""The items each of the user's parties was invoiced most often in the last two years, most
	often first, and in `bought` every item it was ever invoiced, for the First time buy tag.
	Item codes only: no quantity, rate or amount leaves the invoices.
	Both hold positions in `codes`, so the tablet can keep them for thousands of parties."""
	guard()
	listed = [row.item_code for row in settings().items]
	mine = my_customers()
	if not listed or (mine is not None and not mine):
		return {"codes": [], "parties": {}, "bought": {}}

	invoice = frappe.qb.DocType("Sales Invoice")
	line = frappe.qb.DocType("Sales Invoice Item")
	recent = Case().when(invoice.posting_date >= add_years(today(), -USUAL_YEARS), invoice.name)
	query = (
		frappe.qb.from_(line)
		.join(invoice)
		.on(line.parent == invoice.name)
		.select(
			invoice.customer,
			line.item_code,
			Count(recent).distinct().as_("times"),
			Max(invoice.posting_date).as_("last"),
		)
		.where(invoice.docstatus == 1)
		.where(invoice.is_return == 0)
		.where(line.item_code.isin(listed))
		.groupby(invoice.customer, line.item_code)
	)
	if mine is not None:
		query = query.where(invoice.customer.isin(list(mine)))

	position = {code: i for i, code in enumerate(listed)}
	parties, bought = {}, {}
	for row in sorted(query.run(as_dict=True), key=lambda r: (r.times, str(r.last)), reverse=True):
		if row.item_code not in position:
			continue
		bought.setdefault(row.customer, []).append(position[row.item_code])
		codes = parties.setdefault(row.customer, [])
		if row.times and len(codes) < USUAL_ITEMS:
			codes.append(position[row.item_code])
	return {"codes": listed, "parties": parties, "bought": bought}


def order_payload(doc):
	# The rate as booked, for the screen. Not when the order is in another currency than its price list.
	same = doc.currency == doc.price_list_currency
	return {
		"name": doc.name,
		"client_uuid": doc.oms_client_uuid,
		"customer": doc.customer,
		"customer_name": doc.customer_name,
		"delivery_date": str(doc.delivery_date or ""),
		"docstatus": doc.docstatus,
		"modified": str(doc.modified),
		"transaction_date": str(doc.transaction_date),
		"discount_status": doc.oms_discount_status or "",
		"items": [
			{
				"row": d.name,
				"code": d.item_code,
				"name": d.item_name,
				"qty": d.qty,
				"uom": d.uom,
				"remarks": d.oms_delivery_remarks or "",
				"rate": flt(d.rate) if same else 0,
				"discount": flt(d.oms_discount),
			}
			for d in doc.items
		],
	}


def parse_order(order: str | dict):
	"""Check what the tablet sent before any of it reaches a document."""
	try:
		data = json.loads(order) if isinstance(order, str) else order
	except ValueError:
		data = None
	if not isinstance(data, dict) or not UUID.fullmatch(str(data.get("client_uuid") or "")):
		frappe.throw(_("This order could not be read."))
	lines = data.get("items")
	if not data.get("customer") or not lines or not isinstance(lines, list):
		frappe.throw(_("An order needs a party and at least one item."))
	if len(lines) > MAX_LINES or not all(isinstance(line, dict) and line.get("code") for line in lines):
		frappe.throw(_("This order could not be read."))
	for line in lines:
		qty = flt(line.get("qty"))
		if not math.isfinite(qty) or not 0 < qty <= MAX_QTY:
			frappe.throw(_("Enter a quantity between 0 and {0} for {1}.").format(MAX_QTY, line["code"]))
		line["qty"] = qty
		if line.get("discount") is not None:
			percent = flt(line["discount"], 2)
			if not math.isfinite(percent) or not 0 <= percent < 100:
				frappe.throw(_("Enter a discount between 0 and 99 for {0}.").format(line["code"]))
			line["discount"] = percent
		line["remarks"] = str(line.get("remarks") or "")[:MAX_REMARKS]
	return data


def item_uoms(codes: list):
	"""Units each item may be ordered in: its stock unit and its own conversions."""
	uoms = {
		i.name: {i.stock_uom}
		for i in frappe.get_all("Item", filters={"name": ["in", codes]}, fields=["name", "stock_uom"])
	}
	for d in frappe.get_all(
		"UOM Conversion Detail",
		filters={"parenttype": "Item", "parent": ["in", codes]},
		fields=["parent", "uom"],
	):
		uoms.setdefault(d.parent, set()).add(d.uom)
	return uoms


@frappe.whitelist(methods=["POST"])
def save_order(order: str | dict):
	"""Create or update the draft Sales Order for one tablet order. Safe to repeat:
	the tablet's `client_uuid` identifies the order."""
	guard()
	data = parse_order(order)
	try:
		return store_order(data)
	except frappe.UniqueValidationError:
		# The same order arrived twice at once and the other request won: update that one.
		frappe.db.rollback()
		frappe.clear_messages()
		return store_order(data)


def price_list_for(customer: str, season: str | None):
	"""The season's price list from OMS Settings, for every party. The party's own one only when there is no
	season list, or when the party is billed in another currency and has a list in it (export)."""
	party = frappe.db.get_value(
		"Customer", customer, ["default_price_list", "default_currency"], as_dict=True
	)
	own = party.default_price_list and frappe.db.get_value(
		"Price List",
		{"name": party.default_price_list, "enabled": 1, "selling": 1},
		["name", "currency"],
		as_dict=True,
	)
	if not own:
		return season
	if not season:
		return own.name
	abroad = own.currency == party.default_currency != frappe.db.get_value("Price List", season, "currency")
	return own.name if abroad else season


def user_branch(conf) -> str | None:
	"""The Cost Center for new orders of this user: their own default, else the one that stands for their
	default Location, else the one in OMS Settings."""
	meta = frappe.get_meta("Cost Center")
	wanted = {"company": conf.company, "is_group": 0, "disabled": 0}
	own = frappe.defaults.get_user_default("Cost Center")
	found = own and frappe.db.get_value("Cost Center", {"name": own, **wanted})
	location = frappe.defaults.get_user_default("Location")
	if not found and location and meta.has_field("mirror_location"):
		found = frappe.db.get_value("Cost Center", {"mirror_location": location, **wanted})
	return found or conf.cost_center


def linked(doctype: str, name: str | None, field: str) -> str | None:
	if name and frappe.get_meta(doctype).has_field(field):
		return frappe.db.get_value(doctype, name, field)


def set_branch(doc, conf):
	"""The branch of a new order and the company address that goes with it. Left alone, ERPNext picks any
	address linked to the company, and one without a GSTIN refuses the order."""
	address = None
	if conf.cost_center:
		doc.cost_center = user_branch(conf)
		location = linked("Cost Center", doc.cost_center, "mirror_location")
		address = linked("Cost Center", doc.cost_center, "linked_address")
	else:
		location = frappe.defaults.get_user_default("Location") or conf.location
	if doc.meta.has_field("location"):
		doc.location = location
		address = address or linked("Location", location, "linked_address")
	if not address:
		return
	doc.company_address = address
	if doc.meta.has_field("company_gstin"):
		doc.company_gstin = frappe.db.get_value("Address", address, "gstin")


def branch_rows(doc, conf):
	"""ERPNext gives item and tax rows the company's default Cost Center. They get the order's own, unless the
	item has another one of its own."""
	if not conf.cost_center or not doc.cost_center:
		return
	usual = frappe.get_cached_value("Company", doc.company, "cost_center")
	for row in [*doc.items, *doc.taxes]:
		if not row.cost_center or row.cost_center == usual:
			row.cost_center = doc.cost_center


def add_tax_rows(doc):
	"""ERPNext picks the tax template on the server, but its rows are filled in by the Desk
	form. Without them a same-state order is saved with no GST at all."""
	doc.run_method("set_missing_values")
	if doc.taxes_and_charges and not doc.taxes:
		for row in get_taxes_and_charges("Sales Taxes and Charges Template", doc.taxes_and_charges):
			doc.append("taxes", row)


def open_draft(customer: str, **kwargs):
	"""The party's one draft from the app, if it has one."""
	return frappe.db.get_value(
		"Sales Order",
		{"customer": customer, "docstatus": 0, "oms_order": 1},
		order_by="modified desc",
		**kwargs,
	)


def draft_to_join(data: dict):
	"""For an order the server has not seen as its own: the draft its lines belong in."""
	# Two tablets saving for one party must not both find no draft.
	frappe.db.get_value("Customer", data["customer"], "name", for_update=True)
	# Its lines may already be in a draft that has been submitted since (the reply was lost).
	sent = frappe.db.get_value(
		"Sales Order Item", {"oms_source_id": data["client_uuid"], "docstatus": 1}, "parent"
	)
	if sent:
		frappe.throw(_("Order {0} is already submitted and cannot be changed.").format(sent))
	return open_draft(data["customer"], for_update=True)


def store_order(data: dict):
	check_customer(data["customer"])
	lines = data["items"]
	source = data["client_uuid"]
	conf = settings()
	allowed = {row.item_code for row in conf.items}
	name = frappe.db.get_value("Sales Order", {"oms_client_uuid": source})
	if data.get("name") and not name:
		# Cancelled from another tablet or deleted in the office: do not bring it back.
		frappe.throw(_("Order {0} was cancelled.").format(data["name"]))
	join = None if name else draft_to_join(data)

	if name or join:
		doc = frappe.get_doc("Sales Order", name or join, for_update=True)
		doc.check_permission("write")
		if doc.docstatus != 0:
			frappe.throw(_("Order {0} is already submitted and cannot be changed.").format(name))
		if doc.customer != data["customer"]:
			frappe.throw(_("The party of a saved order cannot be changed."))
	else:
		doc = frappe.new_doc("Sales Order")
		doc.update(
			{
				"oms_client_uuid": source,
				"oms_order": 1,
				"customer": data["customer"],
				"company": conf.company,
				"transaction_date": min(getdate(data.get("order_date") or today()), getdate(today())),
				"order_type": "Sales",
			}
		)
		# A party billed in another currency (export) is ordered in that currency.
		currency = frappe.db.get_value("Customer", data["customer"], "default_currency")
		if currency:
			doc.currency = currency
		price_list = price_list_for(data["customer"], conf.price_list)
		if price_list:
			doc.selling_price_list = price_list
		set_branch(doc, conf)

	if join:
		# The draft keeps its own lines and dates; this order's lines are added to it.
		delivery = doc.delivery_date
		kept = [d for d in doc.items if d.oms_source_id != source]
		# Sent before and the reply was lost: replace those lines instead of adding them twice.
		earlier = [d for d in doc.items if d.oms_source_id == source]
		existing = {}
		for line, row in zip(lines, earlier, strict=False):
			line["row"] = row.name
			existing[row.name] = row
	else:
		# Someone else (the accounts team) changed it after the tablet last read it, or
		# another tablet added lines to it that this one has never seen.
		known = {line.get("row") for line in lines}
		unseen = any(d.oms_source_id and d.name not in known for d in doc.items)
		if (
			name
			and (doc.modified_by != frappe.session.user or unseen)
			and str(doc.modified) != str(data.get("modified") or "")
		):
			frappe.throw(
				_("Order {0} was changed in the office. Load the office copy and edit again.").format(name)
			)
		# Chosen by the sales person, never filled in here. A saved draft keeps the one it has.
		delivery = data.get("delivery_date") or doc.delivery_date
		if not delivery:
			frappe.throw(_("Choose a delivery date to send this order."))
		if getdate(delivery) < getdate(doc.transaction_date):
			frappe.throw(_("Delivery date cannot be before the order date."))
		doc.delivery_date = delivery
		kept = []
		existing = {d.name: d for d in doc.items}

	uoms = item_uoms([line["code"] for line in lines])
	lines_before = discount.signature(doc) if doc.name else None
	doc.set("items", [])
	for row in kept:
		row.idx = len(doc.items) + 1
		doc.items.append(row)
	added = []
	for line in lines:
		code, qty, uom = line["code"], line["qty"], line.get("uom")
		row = existing.pop(line.get("row"), None)
		# Keep the saved row (and any rate the accounts team set) unless item or unit changed.
		if row and row.item_code == code and row.uom == uom:
			row.qty = qty
			row.idx = len(doc.items) + 1
			doc.items.append(row)
		else:
			if code not in allowed:
				frappe.throw(_("Item {0} is not available in the order app.").format(code))
			if uom not in uoms.get(code, ()):
				frappe.throw(_("{0} is not a unit of item {1}.").format(uom, code))
			row = doc.append("items", {"item_code": code, "qty": qty, "uom": uom})
			if join:
				row.oms_source_id = source
		row.delivery_date = delivery
		row.oms_delivery_remarks = line["remarks"]
		added.append(row)

	add_tax_rows(doc)
	branch_rows(doc, conf)
	three = discount.three_discounts()
	for line, row in zip(lines, added, strict=True):
		# An older copy of the app sends no discount: leave what is there.
		percent = line.get("discount")
		if percent is not None and percent != flt(row.oms_discount):
			discount.apply(row, percent, three)
	discount.after_app_change(doc, lines_before)
	doc.flags.from_oms = True
	doc.save()
	result = order_payload(doc)
	if join:
		# Which of the rows are the ones just sent, so the tablet can tell them from the rest.
		result["joined"] = [row.name for row in added]
	return result


@frappe.whitelist()
def get_draft(customer: str):
	"""The party's open app draft, for the tablet to continue instead of starting another."""
	guard()
	check_customer(customer)
	name = open_draft(customer)
	if not name:
		return None
	doc = frappe.get_doc("Sales Order", name)
	doc.check_permission("write")
	return order_payload(doc)


@frappe.whitelist()
def get_order(name: str):
	guard()
	doc = frappe.get_doc("Sales Order", name)
	doc.check_permission("read")
	if not doc.oms_client_uuid:
		frappe.throw(_("This order was not made in the order app."))
	check_customer(doc.customer)
	return order_payload(doc)


@frappe.whitelist(methods=["POST"])
def cancel_order(name: str, modified: str):
	"""Remove a draft made in the app. `modified` is the copy the tablet shows: anything newer has
	changes the salesperson has not seen, so it is refused. Frappe keeps a copy in Deleted Document."""
	guard()
	if not frappe.db.exists("Sales Order", name):
		return  # Already gone: the reply to an earlier request was lost.
	doc = frappe.get_doc("Sales Order", name, for_update=True)
	check_customer(doc.customer)
	if not doc.oms_client_uuid:
		frappe.throw(_("This order was not made in the order app."))
	if doc.docstatus != 0:
		frappe.throw(_("Order {0} is already submitted. Ask the office to cancel it.").format(name))
	doc.check_permission("write")
	if str(doc.modified) != str(modified):
		frappe.throw(
			_("Order {0} was changed after you opened it. Load the office copy and check it first.").format(
				name
			)
		)
	# The app's role has no delete right on Sales Order; the checks above are the right to do this.
	frappe.delete_doc("Sales Order", name, ignore_permissions=True)


@frappe.whitelist()
def list_orders(txt: str = ""):
	guard()
	filters = [["oms_client_uuid", "is", "set"]]
	mine = my_customers()
	if mine is not None:
		if not mine:
			return []
		filters.append(["customer", "in", list(mine)])
	if txt.strip():
		filters.append(["customer_name", "like", "%{}%".format(txt.strip())])
	return frappe.get_list(
		"Sales Order",
		filters=filters,
		fields=[
			"name",
			"customer_name",
			"transaction_date",
			"docstatus",
			"total_qty",
			"oms_client_uuid",
			"oms_discount_status",
		],
		order_by="modified desc",
		limit_page_length=50,
	)
