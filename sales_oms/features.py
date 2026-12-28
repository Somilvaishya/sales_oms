"""What this site offers in the app, for the page to show or leave out."""

import frappe
from frappe.utils import cint

from sales_oms import ledger, whatsapp


def for_page() -> dict:
	if frappe.session.user == "Guest":
		return {}
	return {
		"ledger": ledger.available(),
		"whatsapp": whatsapp.offered(),
		"delivery_days": cint(frappe.get_cached_doc("OMS Settings").delivery_days),
	}
