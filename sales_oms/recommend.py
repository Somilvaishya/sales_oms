"""What to offer a party first, and what to offer instead of an item that is short.

The order of the tiles weighs (OMS Settings, Off to High): what the party bought before the recent months, stock
that should move, and best sellers. What it was billed in the recent months is not recommended at all.

Stock never leaves the server, not even as "low" or "out": the tablet gets one mixed number for each item."""

import json
import math

import frappe
from frappe import _
from frappe.query_builder import Case
from frappe.query_builder.functions import Count, Max, Sum
from frappe.utils import add_months, cint, flt, getdate, today

from sales_oms.api import MAX_LINES, guard, settings
from sales_oms.prices import read as read_prices
from sales_oms.scope import my_customers

WEIGHTS = {"Off": 0, "Low": 1, "Medium": 2, "High": 3}
PARTY_ITEMS = 40  # of the earlier history of one party; keeps the tablet's copy small
COVER_MONTHS = 12  # stock for a year or more is as pressing as it gets


def weight(value: str | None) -> int:
	return WEIGHTS.get(value or "Medium", 2)


def listed_items(conf) -> list:
	return frappe.get_all(
		"Item",
		{"name": ["in", [row.item_code for row in conf.items]], "disabled": 0, "is_sales_item": 1},
		["name", "item_group", "stock_uom", "is_stock_item", "variant_of"],
		limit_page_length=0,
	)


def warehouses(conf) -> list:
	"""Those of the settings, groups with all below them; without any, the company's, but not goods in transit."""
	fields = ["name", "is_group", "lft", "rgt"]
	chosen = [row.warehouse for row in conf.warehouses]
	if not chosen:
		filters = {"company": conf.company, "is_group": 0, "disabled": 0}
		rows = frappe.get_all("Warehouse", filters, ["name", "warehouse_type"], limit_page_length=0)
		return [r.name for r in rows if r.warehouse_type != "Transit"]
	names = set()
	for r in frappe.get_all("Warehouse", {"name": ["in", chosen]}, fields, limit_page_length=0):
		if r.is_group:
			below = {"lft": [">", r.lft], "rgt": ["<", r.rgt], "is_group": 0}
			names.update(frappe.get_all("Warehouse", below, pluck="name", limit_page_length=0))
		else:
			names.add(r.name)
	return list(names)


def free_stock(conf, codes: list) -> dict:
	"""{item: stock less what submitted orders still have to get}, in the stock unit."""
	free = dict.fromkeys(codes, 0.0)
	places = warehouses(conf)
	if places:
		rows = frappe.get_all(
			"Bin",
			{"item_code": ["in", codes], "warehouse": ["in", places]},
			["item_code", "actual_qty"],
			limit_page_length=0,
		)
		for row in rows:
			free[row.item_code] += flt(row.actual_qty)
	order = frappe.qb.DocType("Sales Order")
	line = frappe.qb.DocType("Sales Order Item")
	waiting = (line.qty - line.delivered_qty) * line.conversion_factor
	rows = (
		frappe.qb.from_(line)
		.join(order)
		.on(line.parent == order.name)
		.select(line.item_code, Sum(waiting).as_("qty"))
		.where((order.docstatus == 1) & (order.company == conf.company) & (order.status != "Closed"))
		.where((line.qty > line.delivered_qty) & (line.delivered_by_supplier == 0))
		.where(line.item_code.isin(codes))
		.groupby(line.item_code)
	).run(as_dict=True)
	for row in rows:
		free[row.item_code] -= flt(row.qty)
	return free


def history(codes: list, start, recent, customers: list | None = None, by_party: bool = True) -> list:
	"""Invoiced quantity in the stock unit, less returns: `old` from `start` up to `recent`, `new` since."""
	invoice = frappe.qb.DocType("Sales Invoice")
	line = frappe.qb.DocType("Sales Invoice Item")
	before = invoice.posting_date < recent
	keys = [invoice.customer, line.item_code] if by_party else [line.item_code]
	query = (
		frappe.qb.from_(line)
		.join(invoice)
		.on(line.parent == invoice.name)
		.select(
			*keys,
			Sum(Case().when(before, line.stock_qty).else_(0)).as_("old"),
			Sum(Case().when(before, 0).else_(line.stock_qty)).as_("new"),
			Max(Case().when(before & (invoice.is_return == 0), invoice.posting_date)).as_("last"),
			Count(Case().when(invoice.is_return == 0, invoice.name)).distinct().as_("times"),
		)
		.where((invoice.docstatus == 1) & (invoice.posting_date >= start))
		.where(line.item_code.isin(codes))
		.groupby(*keys)
	)
	if customers is not None:
		query = query.where(invoice.customer.isin(customers))
	return query.run(as_dict=True)


@frappe.whitelist()
def get_recommendations():
	"""`codes`: items; `base`: one number for each, or null for what is not to be recommended; `best`: positions of
	best sellers; `parties`: {party: [[position, old qty, its last month, recent qty]]}."""
	guard()
	conf = settings()
	items = listed_items(conf) if cint(conf.recommend) and conf.items else []
	if not items:
		return {"on": 0}
	codes = [i.name for i in items]
	months = max(1, cint(conf.recent_months) or 3)
	years = max(1, cint(conf.history_years) or 2)
	recent, start = getdate(add_months(today(), -months)), getdate(add_months(today(), -12 * years))

	sales = {row.item_code: row for row in history(codes, start, recent, by_party=False)}
	free = free_stock(conf, codes)
	most_free = max([1.0, *free.values()])
	most_sold = max([1, *(row.times for row in sales.values())])
	base, best = [], []
	for at, item in enumerate(items):
		sold = sales.get(item.name) or frappe._dict(old=0, new=0, times=0)
		stock = 0
		if item.is_stock_item:
			if free[item.name] <= 0:
				base.append(None)
				continue
			monthly = max(0, flt(sold.old) + flt(sold.new)) / (12 * years)
			cover = min(1, free[item.name] / monthly / COVER_MONTHS) if monthly else 1
			stock = cover * math.log1p(free[item.name]) / math.log1p(most_free)
		popular = sold.times / most_sold
		if sold.times > 1 and popular >= 0.7:
			best.append(at)
		base.append(round(weight(conf.weigh_stock) * stock + weight(conf.weigh_sellers) * popular, 2))

	mine = my_customers()
	position = {code: at for at, code in enumerate(codes)}
	parties = {}
	if mine is None or mine:
		for row in history(codes, start, recent, None if mine is None else list(mine)):
			old, new = max(0, flt(row.old, 2)), max(0, flt(row.new, 2))
			if old or new:
				last = str(row.last)[:7] if old and row.last else ""
				parties.setdefault(row.customer, []).append([position[row.item_code], old, last, new])
	for customer, rows in parties.items():
		# All of the recent ones: the tablet would recommend an item it does not know was just bought.
		earlier = sorted((r for r in rows if not r[3]), key=lambda r: r[1], reverse=True)
		parties[customer] = [r for r in rows if r[3]] + earlier[:PARTY_ITEMS]
	return {
		"on": 1,
		"months": months,
		"weigh_party": weight(conf.weigh_party),
		"codes": codes,
		"base": base,
		"best": best,
		"parties": parties,
	}


@frappe.whitelist(methods=["POST"])
def get_switches(lines: str | list):
	"""{item: another one} for the items of an order that there is not enough of: from the same item group, enough
	in stock, and closest in price."""
	guard()
	conf = settings()
	lines = json.loads(lines) if isinstance(lines, str) else lines
	if not isinstance(lines, list) or len(lines) > MAX_LINES or not all(isinstance(x, dict) for x in lines):
		frappe.throw(_("This order could not be read."))
	items = {i.name: i for i in listed_items(conf)} if cint(conf.recommend) and conf.items else {}
	asked = [x for x in lines if x.get("code") in items]
	if not asked:
		return {}

	factors = {}
	for d in frappe.get_all(
		"UOM Conversion Detail",
		{"parenttype": "Item", "parent": ["in", [x["code"] for x in asked]]},
		["parent", "uom", "conversion_factor"],
		limit_page_length=0,
	):
		factors[d.parent, d.uom] = flt(d.conversion_factor)
	wanted = {}
	for x in asked:
		wanted[x["code"]] = wanted.get(x["code"], 0) + flt(x.get("qty")) * factors.get(
			(x["code"], x.get("uom")), 1
		)

	free = free_stock(conf, list(items))
	short = [c for c, qty in wanted.items() if items[c].is_stock_item and free[c] < qty]
	if not short:
		return {}
	rates = {}
	if conf.price_list:
		rates = read_prices(
			conf.price_list, set(items) | {i.variant_of for i in items.values() if i.variant_of}
		)

	def price(code):
		own = rates.get(code) or rates.get(items[code].variant_of) or {}
		return own.get(items[code].stock_uom) or own.get("") or 0

	taken = set(wanted)
	out = {}
	for code in short:
		others = [
			c
			for c, i in items.items()
			if i.item_group == items[code].item_group
			and i.is_stock_item
			and c not in taken
			and free[c] >= wanted[code]
		]
		if not others:
			continue
		here = price(code)
		# Without a price on both sides there is nothing to compare: those come last, most stock first.
		choice = min(
			others, key=lambda c: (not (here and price(c)), abs(price(c) - here) if here else 0, -free[c])
		)
		out[code] = choice
		taken.add(choice)
	return out
