"""Mobile numbers: one spelling, and those a party has in ERPNext."""

import re

import frappe


def mobile(number: str | None) -> str:
	"""919876543210 for an Indian mobile number however it is written, else empty. Digits with the country code
	are what excom and WhatsApp expect."""
	text = (number or "").strip()
	digits = re.sub(r"\D", "", text)
	if text.startswith("+") and not digits.startswith("91"):
		return ""  # another country's: +65 8123 4567 has ten digits too
	digits = re.sub(r"^00", "", digits)
	if len(digits) == 12 and digits.startswith("91"):
		digits = digits[2:]
	elif len(digits) == 11 and digits.startswith("0"):
		digits = digits[1:]
	return f"91{digits}" if re.fullmatch(r"[6-9]\d{9}", digits) else ""


def grouped(number: str) -> str:
	return f"+91 {number[2:7]} {number[7:]}"


def contacts_of(customer: str) -> list:
	"""The customer's contacts, each with every number it holds."""
	names = frappe.get_all(
		"Dynamic Link",
		{"parenttype": "Contact", "link_doctype": "Customer", "link_name": customer},
		pluck="parent",
		distinct=True,
	)
	if not names:
		return []
	fields = ["name", "first_name", "last_name", "mobile_no", "phone", "is_primary_contact", "owner"]
	if frappe.get_meta("Contact").has_field("designation"):
		fields.append("designation")
	contacts = frappe.get_all(
		"Contact", {"name": ["in", names]}, fields, order_by="is_primary_contact desc, name"
	)
	rows = frappe.get_all("Contact Phone", {"parent": ["in", names]}, ["parent", "phone"], order_by="idx")
	for c in contacts:
		c.numbers = [c.mobile_no, *(r.phone for r in rows if r.parent == c.name), c.phone]
		c.label = " ".join(filter(None, [c.first_name, c.last_name])) or c.name
	return contacts


def by_office(contact) -> bool:
	"""ERPNext lets every login make contacts of its own. One made by an app user is a number nobody checked."""
	from sales_oms.api import ROLE

	roles = set(frappe.get_roles(contact.owner))
	if ROLE not in roles or contact.owner == "Administrator":
		return True
	perms = frappe.get_meta("Contact").permissions
	return bool(roles & {p.role for p in perms if p.create and not p.if_owner and not p.permlevel})


def party_numbers(customer: str) -> tuple[list, list]:
	"""(usable numbers with the person each belongs to, saved ones that are no Indian mobile numbers)."""
	usable, unusable = {}, []
	# What accounts approved counts whoever made the contact, but only that very number (contacts.py).
	approved = frappe.get_all(
		"OMS Contact Request",
		{"customer": customer, "status": "Approved"},
		["contact", "mobile"],
		as_list=True,
	)
	approved = {(contact, mobile(number)) for contact, number in approved}
	saved = [
		(n, c.label, c.get("designation") or "")
		for c in contacts_of(customer)
		for n in c.numbers
		if (c.name, mobile(n)) in approved or by_office(c)
	]
	saved.append((frappe.db.get_value("Customer", customer, "mobile_no"), "", ""))
	for number, name, designation in saved:
		if good := mobile(number):
			usable.setdefault(
				good, {"number": good, "shown": grouped(good), "name": name, "role": designation}
			)
		elif number and number not in unusable:
			unusable.append(number)
	return list(usable.values()), unusable
