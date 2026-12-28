"""Prices for the app's screens: those of the season's Price List in OMS Settings, the same for every party.
Orders are booked at that list too (api.price_list_for). No list in the settings: no prices are shown.

The tablet keeps them, so they are there without a connection. The rate of an order is still ERPNext's."""

import frappe
from frappe.utils import cint, flt, getdate, today

from sales_oms.api import guard, settings
from sales_oms.scope import my_customers

FIELDS = ["item_code", "uom", "price_list_rate", "customer", "supplier"]
FIELDS += ["batch_no", "packing_unit", "valid_from", "valid_upto"]


@frappe.whitelist()
def get_prices():
	"""{list, currency, flat: one price for every unit, prices: {item: {unit: rate}}, abroad: parties billed in
	another currency, for whom these are not the prices}."""
	guard()
	conf = settings()
	found = conf.price_list and frappe.db.get_value(
		"Price List",
		{"name": conf.price_list, "enabled": 1, "selling": 1},
		["name", "currency", "price_not_uom_dependent"],
		as_dict=True,
	)
	if not found or not conf.items:
		return {"list": "", "currency": "", "flat": 0, "prices": {}, "abroad": []}

	items = frappe.get_all(
		"Item",
		{"name": ["in", [row.item_code for row in conf.items]]},
		["name", "variant_of", "stock_uom"],
		limit_page_length=0,
	)
	rates = read(found.name, {i.name for i in items} | {i.variant_of for i in items if i.variant_of})
	prices = {}
	for item in items:
		# A variant without a price has its template's; a price without a unit is for the stock unit.
		if own := rates.get(item.name) or rates.get(item.variant_of):
			prices[item.name] = {uom or item.stock_uom: rate for uom, rate in own.items()}

	mine = my_customers()
	filters = {"disabled": 0, "default_currency": ["not in", ["", found.currency]]}
	abroad = frappe.get_all("Customer", filters, pluck="name", limit_page_length=0)
	return {
		"list": found.name,
		"currency": found.currency,
		"flat": cint(found.price_not_uom_dependent),
		"prices": prices,
		"abroad": [c for c in abroad if mine is None or c in mine],
	}


def read(price_list: str, codes: set) -> dict:
	"""Today's prices, {item: {unit: rate}}. Left out: those of one party or batch, and those only for a
	multiple of some quantity."""
	rates = {}
	day = getdate(today())
	for p in frappe.get_all(
		"Item Price",
		{"price_list": price_list, "item_code": ["in", list(codes)]},
		FIELDS,
		order_by="valid_from asc",  # the newest is read last and stays
		limit_page_length=0,
	):
		if p.customer or p.supplier or p.batch_no or cint(p.packing_unit):
			continue
		if (p.valid_from and p.valid_from > day) or (p.valid_upto and p.valid_upto < day):
			continue
		rates.setdefault(p.item_code, {})[p.uom or ""] = flt(p.price_list_rate)
	return rates
