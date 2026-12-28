"""The discount a sales person gives in the app, per line. An accountant approves it before the order is submitted.

With Business Needed Solutions on "Triple Compounded" it is D1 and nothing else: D2 and D3 are the office's.
Otherwise it is ERPNext's own discount percentage.

`oms_discount` on the line is what was asked, `oms_discount_status` on the order what became of it. The app's
prices already have the discount, so the draft shows accounts what they are approving."""

import frappe
from frappe import _
from frappe.utils import flt

PENDING, APPROVED, REJECTED = "Pending Approval", "Approved", "Rejected"
APPROVERS = ("Accounts User", "Accounts Manager", "System Manager")


def three_discounts() -> bool:
	return bool(
		"business_needed_solutions" in frappe.get_installed_apps()
		and frappe.get_meta("Sales Order Item").has_field("custom_d1_")
		and frappe.db.get_single_value("BNS Settings", "discount_type") == "Triple Compounded"
	)


def signature(doc) -> list:
	"""What an approval was given for: other goods or quantities need a new one."""
	return sorted((d.item_code, flt(d.qty), d.uom, flt(d.oms_discount)) for d in doc.items)


def apply(row, percent: float, three: bool):
	"""Set the discount of one line and its rate. The price list rate must be known."""
	row.oms_discount = percent
	if three:
		row.custom_d1_ = percent
		if not percent:  # BNS: no D2 without D1
			row.custom_d2_ = row.custom_d3_ = 0
		left = 1.0
		for field in ("custom_d1_", "custom_d2_", "custom_d3_"):
			left *= 1 - flt(row.get(field)) / 100
		percent = 100 - left * 100
	if row.pricing_rules or not flt(row.price_list_rate):
		return  # an offer of ERPNext already set this price, or there is none: accounts decides
	row.discount_percentage = percent
	row.rate = flt(row.price_list_rate * (1 - percent / 100), row.precision("rate"))
	row.discount_amount = flt(row.price_list_rate) - row.rate


def set_status(doc, status: str, user: str | None = None):
	doc.oms_discount_status = status
	doc.oms_discount_by = user
	doc.flags.oms_discount_status = True


def after_app_change(doc, before: list | None):
	"""For the app's save: any discount left waits for approval again when the lines changed."""
	if not any(flt(d.oms_discount) for d in doc.items):
		if before is None or signature(doc) != before:
			set_status(doc, "")
	elif before is None or signature(doc) != before:
		set_status(doc, PENDING)


def validate(doc):
	"""The status changes only through this file, whoever saves the order and however."""
	if doc.flags.oms_discount_status:
		return
	old = doc.get_doc_before_save()
	doc.oms_discount_status = old.oms_discount_status if old else ""
	doc.oms_discount_by = old.oms_discount_by if old else None


def before_submit(doc):
	if doc.get("oms_discount_status") == PENDING:
		frappe.throw(
			_("An accountant must approve or reject the sales person's discount first."),
			title=_("Discount not approved"),
		)


@frappe.whitelist(methods=["POST"])
def decide(name: str, approve: int | str):
	"""Approve the discounts as they now stand in the order, or take them all off."""
	frappe.only_for(APPROVERS)
	doc = frappe.get_doc("Sales Order", name, for_update=True)
	doc.check_permission("write")
	if doc.docstatus != 0 or doc.oms_discount_status != PENDING:
		frappe.throw(_("No discount of this order is waiting for approval."))
	three = three_discounts()
	if frappe.utils.cint(approve):
		# Accounts may have changed the percentage; the app then shows theirs.
		for row in doc.items:
			if flt(row.oms_discount) and not row.pricing_rules:
				now = flt(row.custom_d1_ if three else row.discount_percentage)
				row.db_set("oms_discount", now, update_modified=False)
		# Not a change of the order: the sales person can go on with it.
		doc.db_set(
			{"oms_discount_status": APPROVED, "oms_discount_by": frappe.session.user}, update_modified=False
		)
	else:
		for row in doc.items:
			if flt(row.oms_discount):
				apply(row, 0, three)
		set_status(doc, REJECTED, frappe.session.user)
		doc.save()
	word = _("approved") if frappe.utils.cint(approve) else _("rejected")
	doc.add_comment("Info", _("Discount {0}").format(word))
