"""The party's statement of account for its sales person: the PDF that Download Statement of the Party GL report in
Business Needed Solutions (BNS) gives the office. Only there when that app is installed.

Numbers, layout and page are BNS's own, read from its files each time. Fixed here are the company, the party (one
of the user's own) and the period: the current or the previous fiscal year.

- An app user has no right to GL Entry and gets none. The report runs with the office's rights, after the checks.
- BNS fills its page in the browser. ledger.js does the same on the server, with Node.js, which every bench has."""

import glob
import json
import os
import shutil
import subprocess
from contextlib import contextmanager

import frappe
from erpnext.accounts.utils import get_fiscal_year
from frappe import _
from frappe.utils import add_days, cint, formatdate, getdate, today

from sales_oms.api import guard, settings
from sales_oms.prints import report_pdf
from sales_oms.scope import check_customer

BNS = "business_needed_solutions"
REPORT = f"{BNS}.{BNS}.report.party_gl.party_gl"
YEARS = ("current", "previous")
SECONDS = 60


def available() -> bool:
	return BNS in frappe.get_installed_apps() and bool(
		frappe.db.get_value("Report", {"name": "Party GL", "disabled": 0})
	)


def periods(company: str) -> dict:
	"""{current: (name, from, to), previous: ...}. The current year ends today; one that is not set up is left out."""
	found = {}
	day = getdate(today())
	for key in YEARS:
		year = get_fiscal_year(day, company=company, verbose=0, raise_on_missing=False)
		if not year:
			break
		name, start, end = year
		found[key] = (name, getdate(start), min(getdate(end), getdate(today())))
		day = add_days(getdate(start), -1)
	return found


def check(customer: str):
	guard()
	if not available():
		frappe.throw(_("The party ledger is not set up on this ERP."))
	check_customer(customer)
	if not frappe.db.exists("Customer", customer):
		frappe.throw(_("Customer {0} not found.").format(customer), frappe.DoesNotExistError)


@frappe.whitelist()
def get_years(customer: str):
	check(customer)
	return [
		{"year": key, "name": name, "from": str(start), "to": str(end)}
		for key, (name, start, end) in periods(settings().company).items()
	]


@frappe.whitelist()
def download(customer: str, year: str):
	filename, pdf = statement(customer, year)
	frappe.local.response.filename = filename
	frappe.local.response.filecontent = pdf
	frappe.local.response.type = "pdf"


def statement(customer: str, year: str) -> tuple[str, bytes]:
	"""(file name, PDF) after all checks. Whatever else a request asks for never gets here."""
	check(customer)
	if year not in YEARS:
		frappe.throw(_("Choose the current or the previous fiscal year."))
	company = settings().company
	period = periods(company).get(year)
	if not period:
		frappe.throw(_("This fiscal year is not set up for {0}.").format(company))
	html, abbr = statement_html(company, customer, period[1], period[2])
	dates = f"{period[1]:%Y%m%d}-{period[2]:%Y%m%d}"
	return f"{customer}-{dates} {abbr}.pdf".replace("/", "-"), report_pdf(html)


@contextmanager
def office_rights():
	"""For users without a right to GL Entry, for the time of the report only. Office users keep their own limits."""
	if frappe.has_permission("GL Entry", "read"):
		yield
		return
	session, user, user_perms = frappe.local.session, frappe.session.user, frappe.local.user_perms
	session.user, frappe.local.user_perms = "Administrator", None
	try:
		yield
	finally:
		session.user, frappe.local.user_perms = user, user_perms


def statement_html(company: str, customer: str, start, end) -> tuple[str, str]:
	"""The page Download Statement makes, with the filters the report has when the office opens it."""
	report = frappe.get_module(REPORT)
	filters = frappe._dict(
		company=company,
		from_date=str(start),
		to_date=str(end),
		party=[customer],
		party_name=frappe.db.get_value("Customer", customer, "customer_name"),
		group_by="Group by Voucher (Consolidated)",
		include_dimensions=1,
		show_tds_breakup=1,
	)
	shown = frappe._dict(filters, party=[customer])
	with office_rights():
		columns, rows = report.execute(filters)
		meta = report.get_statement_meta(frappe._dict(shown))
	meta.closing_balance = rows[-1].get("balance") if rows else ""
	html = render(
		{
			"template": frappe.read_file(os.path.join(os.path.dirname(report.__file__), "party_gl.html")),
			"title": _("Party GL"),
			"filters": shown,
			"columns": columns,
			"data": rows,
			"meta": meta,
		}
	)
	return html, meta.company.abbr


# ---- what the browser does for the office
def node() -> str:
	"""Web workers often have a shorter PATH than the bench user: look where bench setups put Node.js too."""
	home = os.path.expanduser("~")
	places = [frappe.conf.get("node_path"), shutil.which("node"), shutil.which("nodejs")]
	places += [f"{home}/.local/bin/node", *sorted(glob.glob(f"{home}/.nvm/versions/node/*/bin/node"))[::-1]]
	for place in places:
		if place and os.access(place, os.X_OK):
			return place
	frappe.throw(_("Node.js was not found on the server. Set node_path in the site config."))


def render(page: dict) -> str:
	from frappe.utils.jinja_globals import bundled_asset
	from frappe.www.printview import get_print_style

	public = frappe.get_app_path("frappe", "public")
	currencies = frappe.get_all(
		"Currency", fields=["name", "symbol", "symbol_on_right", "number_format"], limit_page_length=0
	)
	print_css = os.path.join(frappe.local.sites_path, bundled_asset("print.bundle.css").lstrip("/"))
	page |= {
		"frappe": [
			os.path.join(public, "js/frappe/utils/datatype.js"),
			os.path.join(public, "js/frappe/utils/number_format.js"),
			os.path.join(public, "js/frappe/microtemplate.js"),
		],
		"wrapper": frappe.read_file(os.path.join(public, "html/print_template.html")),
		"bundle_css": frappe.read_file(print_css),
		"print_css": get_print_style(
			frappe.db.get_single_value("Print Settings", "print_style") or "Redesign", for_legacy=True
		),
		"base_url": frappe.utils.get_url(),
		"lang": frappe.local.lang,
		"date_format": frappe.db.get_default("date_format") or "yyyy-mm-dd",
		"sysdefaults": frappe.defaults.get_defaults("__default"),
		"currencies": {c.name: c for c in currencies},
	}
	script = os.path.join(os.path.dirname(__file__), "ledger.js")
	done = subprocess.run(
		[node(), script], input=frappe.as_json(page).encode(), capture_output=True, timeout=SECONDS
	)
	if done.returncode:
		why = done.stderr.decode(errors="replace")[-5000:]
		frappe.log_error("Party ledger: page not made", why, defer_insert=True)  # outlives the rollback
		frappe.throw(_("The ledger could not be made. Ask the office for it."))
	return done.stdout.decode()
