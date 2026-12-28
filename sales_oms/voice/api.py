"""The tablet asks here whether voice is on, for a ticket to start listening, and for help with a phrase it
could not match itself. Neither audio nor what was said is stored."""

import json
import secrets

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils.background_jobs import get_redis_conn

from sales_oms.api import MAX_QTY, MAX_REMARKS, guard
from sales_oms.api import settings as oms_settings
from sales_oms.voice import model

TICKET_SECONDS = 30
MAX_KEYTERMS = 50
MAX_TEXT = 1000
MAX_CANDIDATES = 60
ACTIONS = ("add", "set", "remove")


def voice_settings():
	return frappe.get_cached_doc("OMS Voice Settings")


def check_enabled():
	guard()
	conf = voice_settings()
	if not conf.enabled:
		frappe.throw(_("Voice ordering is switched off."))
	return conf


@frappe.whitelist()
def get_config():
	guard()
	conf = voice_settings()
	return {
		"enabled": bool(conf.enabled),
		"speech": bool(conf.enabled and conf.get_password("sarvam_key", raise_exception=False)),
		"ai": bool(conf.enabled and conf.flow_model),
		"site": frappe.local.site,
		# Only a development bench serves the live connection on a port of its own.
		"port": frappe.conf.socketio_port if frappe._dev_server else None,
	}


@frappe.whitelist(methods=["POST"])
def start(keyterms: list | str | None = None):
	"""A one-time ticket. realtime/handlers.js swaps it for the key, which never reaches the tablet."""
	conf = check_enabled()
	key = conf.get_password("sarvam_key", raise_exception=False)
	if not key:
		frappe.throw(_("Enter the Sarvam API key in OMS Voice Settings."))
	terms = frappe.parse_json(keyterms) or []
	terms = [str(term)[:64] for term in terms if term][:MAX_KEYTERMS]
	ticket = secrets.token_urlsafe(24)
	session = {
		"site": frappe.local.site,
		"user": frappe.session.user,
		"key": key,
		"language": conf.language or "hi-IN",
		"keyterms": terms,
	}
	get_redis_conn().set(f"oms_voice:{ticket}", json.dumps(session), ex=TICKET_SECONDS)
	return ticket


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=120, seconds=60)
def understand(text: str, codes: list | str, lines: list | str | None = None):
	"""Order lines a small model reads out of a phrase, from the likely items the tablet names.
	Only suggestions: every item, unit and quantity is checked here, and the salesperson taps to accept."""
	conf = check_enabled()
	text = (text or "").strip()[:MAX_TEXT]
	if not conf.flow_model or not text:
		return []

	listed = {row.item_code for row in oms_settings().items}
	codes = [c for c in frappe.parse_json(codes) or [] if isinstance(c, str) and c in listed]
	items = item_details(list(dict.fromkeys(codes))[:MAX_CANDIDATES])
	if not items:
		return []
	in_order = [
		{"code": line.get("code"), "qty": line.get("qty"), "unit": line.get("uom")}
		for line in (frappe.parse_json(lines) or [])[:MAX_CANDIDATES]
		if isinstance(line, dict) and line.get("code") in items
	]
	return checked(model.read_order(conf.flow_model, text, items, in_order), items)


def item_details(codes):
	if not codes:
		return {}
	items = {
		row.name: {"name": row.item_name, "uoms": [row.stock_uom]}
		for row in frappe.get_all(
			"Item",
			{"name": ["in", codes], "disabled": 0},
			["name", "item_name", "stock_uom"],
			limit_page_length=0,
		)
	}
	for row in frappe.get_all(
		"UOM Conversion Detail",
		{"parenttype": "Item", "parent": ["in", list(items)]},
		["parent", "uom"],
		order_by="idx",
		limit_page_length=0,
	):
		if row.uom not in items[row.parent]["uoms"]:
			items[row.parent]["uoms"].append(row.uom)
	return items


def checked(rows, items):
	out = []
	for row in rows if isinstance(rows, list) else []:
		if not isinstance(row, dict) or row.get("code") not in items or row.get("action") not in ACTIONS:
			continue
		try:
			qty = float(row.get("qty") or 0)
		except (TypeError, ValueError):
			continue
		if row["action"] != "remove" and not 0 < qty <= MAX_QTY:
			continue
		uoms = {uom.lower(): uom for uom in items[row["code"]]["uoms"]}
		out.append(
			{
				"action": row["action"],
				"code": row["code"],
				"qty": int(qty) if qty == int(qty) else qty,
				"uom": uoms.get(str(row.get("unit") or "").lower(), ""),
				"remarks": str(row.get("remarks") or "")[:MAX_REMARKS],
				"discount": percent(row.get("discount")),
			}
		)
	return out[:20]


def percent(value) -> float:
	"""0 for anything that is no discount the app allows."""
	try:
		value = float(value or 0)
	except (TypeError, ValueError):
		return 0
	return value if 0 < value <= 99 else 0
