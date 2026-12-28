"""PDFs of the app: a Sales Order in the format the office prints it in, and the engine for the pending sheet."""

import shutil

import frappe
from frappe.utils.pdf import get_pdf
from frappe.utils.print_format import download_pdf, report_to_pdf

BNS_TABLE = "BNS Settings Print Format"


def order_format() -> str | None:
	"""The first usable Sales Order format of BNS Settings. None is the default of Sales Order itself."""
	if "business_needed_solutions" not in frappe.get_installed_apps() or not frappe.db.table_exists(
		BNS_TABLE
	):
		return None
	for name in frappe.get_all(
		BNS_TABLE,
		{"parenttype": "BNS Settings", "doctype_map": "Sales Order"},
		pluck="print_format",
		order_by="idx",
	):
		if name and frappe.db.get_value(
			"Print Format", {"name": name, "doc_type": "Sales Order", "disabled": 0}
		):
			return name
	return None


@frappe.whitelist()
def order(name: str):
	"""Frappe checks the right to print this order."""
	download_pdf("Sales Order", name, format=order_format())


def order_pdf(name: str) -> bytes:
	return taken(lambda: order(name))


def taken(make) -> bytes:
	"""Frappe's PDF functions write into the reply. Take the file from there and leave the reply as it was."""
	reply = frappe.local.response
	frappe.local.response = frappe._dict(docs=[])
	try:
		make()
		return frappe.local.response.filecontent
	finally:
		frappe.local.response = reply


def report_pdf(html: str) -> bytes:
	"""The PDF Desk makes of a report's page, with its repeated header and footer."""
	if not shutil.which("wkhtmltopdf"):
		# WeasyPrint does not repeat them. BNS pulls its header up by 20 mm for wkhtmltopdf; Chrome would cut that off.
		html = html.replace(
			"</head>", "<style>.print-heading { margin-top: 0 !important; }</style></head>", 1
		)
		return to_pdf(html, "chrome")
	return taken(lambda: report_to_pdf(html, "Portrait"))


def to_pdf(html: str, first: str | None = None) -> bytes:
	"""wkhtmltopdf where it is installed; else what Frappe 16 brings along."""
	if not shutil.which("wkhtmltopdf"):
		chosen = frappe.db.get_single_value("Print Settings", "pdf_generator")
		for engine in dict.fromkeys([first or chosen, "WeasyPrint", "chrome"]):
			for hook in frappe.get_hooks("pdf_generator") if engine else ():
				try:
					pdf = frappe.call(
						hook, print_format=None, html=html, options={}, output=None, pdf_generator=engine
					)
				except Exception:
					frappe.logger("sales_oms").warning(f"PDF: {engine} failed", exc_info=True)
					continue
				if pdf:
					return pdf
	return get_pdf(
		html, {"margin-top": "10mm", "margin-bottom": "10mm", "margin-left": "9mm", "margin-right": "9mm"}
	)
