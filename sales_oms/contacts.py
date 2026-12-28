"""A party without a mobile number: its sales person proposes one, accounts approves it, and only then it is a
contact of the customer. The status changes only through this file, whoever saves the request and however."""

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from sales_oms.api import guard
from sales_oms.discount import APPROVERS
from sales_oms.phone import by_office, contacts_of, grouped, mobile, party_numbers
from sales_oms.scope import check_customer

DOCTYPE = "OMS Contact Request"
WAITING, APPROVED, REJECTED, WITHDRAWN = "Waiting", "Approved", "Rejected", "Withdrawn"
PER_DAY = 20
NEWS_DAYS = 7
OPEN = ("person", "designation", "mobile")  # what accounts may correct
NAME_LENGTH = 60  # a contact's ID is this and the customer's, 140 together


def validate(doc):
	if doc.flags.from_app:
		return
	old = doc.get_doc_before_save()
	if not old:
		frappe.throw(_("Contact details are proposed in the order app."), frappe.PermissionError)
	if old.status != WAITING:
		frappe.throw(_("This request is already {0}.").format(_(old.status).lower()))
	for field in doc.meta.get_valid_columns():
		if field not in OPEN and field not in ("modified", "modified_by"):
			doc.set(field, old.get(field))
	doc.person = tidy(doc.person)
	doc.designation = tidy(doc.designation)
	doc.mobile = checked(doc.mobile)


def tidy(text: str | None) -> str:
	return " ".join(str(text or "").split())[:NAME_LENGTH]


def checked(number: str) -> str:
	good = mobile(number)
	if not good:
		frappe.throw(_("Enter an Indian mobile number: 10 digits, starting with 6, 7, 8 or 9."))
	return grouped(good)


def latest(customer: str) -> dict | None:
	"""The party's last request, for the app. An approved one only while it is news."""
	found = frappe.get_all(
		DOCTYPE,
		{"customer": customer, "status": ["!=", WITHDRAWN]},
		["name", "status", "person", "designation", "mobile", "reason", "asked_by", "decided_on"],
		order_by="asked_on desc",
		limit=1,
	)
	if not found:
		return None
	row = found[0]
	row.mine = row.pop("asked_by") == frappe.session.user
	decided = row.pop("decided_on")
	if row.status == APPROVED and decided < frappe.utils.add_days(now_datetime(), -NEWS_DAYS):
		return None
	return row


@frappe.whitelist(methods=["POST"])
def ask(customer: str, person: str, mobile: str, designation: str = ""):
	from sales_oms.whatsapp import offered

	guard()
	check_customer(customer)
	if not any(offered().values()):
		frappe.throw(_("Sending on WhatsApp is not set up."))
	number = checked(mobile)
	person = tidy(person)
	if not person:
		frappe.throw(_("Enter the person's name."))
	lock(customer)  # two tablets asking for one party must not both find none waiting
	if party_numbers(customer)[0]:
		frappe.throw(_("This party has a mobile number already. The office can change it in ERPNext."))
	if frappe.db.get_value(DOCTYPE, {"customer": customer, "status": WAITING}, "name", for_update=True):
		frappe.throw(_("Contact details of this party are already waiting for accounts."))
	since = frappe.utils.add_days(now_datetime(), -1)
	if frappe.db.count(DOCTYPE, {"asked_by": frappe.session.user, "asked_on": [">", since]}) >= PER_DAY:
		frappe.throw(_("You have sent {0} contacts today. Go on tomorrow.").format(PER_DAY))
	doc = frappe.new_doc(DOCTYPE)
	doc.update(
		{
			"customer": customer,
			"person": person,
			"designation": tidy(designation),
			"mobile": number,
			"status": WAITING,
			"asked_by": frappe.session.user,
			"asked_on": now_datetime(),
		}
	)
	doc.flags.from_app = True
	doc.insert(ignore_permissions=True)
	return latest(customer)


def lock(customer: str):
	"""One change at a time for a party, each seeing what the one before has done."""
	frappe.db.rollback()  # nothing is written yet
	if not frappe.db.get_value("Customer", customer, "name", for_update=True):
		frappe.throw(_("Customer {0} not found.").format(customer), frappe.DoesNotExistError)


def waiting(name: str):
	customer = frappe.db.get_value(DOCTYPE, name, "customer")
	if not customer:
		frappe.throw(_("This request does not exist any more."), frappe.DoesNotExistError)
	lock(customer)
	doc = frappe.get_doc(DOCTYPE, name, for_update=True)
	if doc.status != WAITING:
		frappe.throw(_("This request is already {0}.").format(_(doc.status).lower()))
	return doc


def close(doc, status: str, **values):
	doc.update({"status": status, "decided_by": frappe.session.user, "decided_on": now_datetime(), **values})
	doc.flags.from_app = True
	doc.save(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def withdraw(name: str):
	guard()
	doc = waiting(name)
	check_customer(doc.customer)
	if doc.asked_by != frappe.session.user:
		frappe.throw(_("Only the person who asked can take this back."), frappe.PermissionError)
	close(doc, WITHDRAWN)


# ---- accounts
def may_decide(doc) -> bool:
	roles = set(frappe.get_roles())
	return "System Manager" in roles or bool(roles & set(APPROVERS) and doc.asked_by != frappe.session.user)


@frappe.whitelist()
def for_accounts(name: str):
	"""What accounts needs to know: who else has this number, and contacts of the customer without one."""
	frappe.only_for(APPROVERS)
	doc = frappe.get_doc(DOCTYPE, name)
	doc.check_permission("read")
	return {
		"may_decide": may_decide(doc),
		"others": others_with(mobile(doc.mobile), doc.customer),
		"without_number": [{"name": c.name, "label": c.label} for c in without_number(doc.customer)],
	}


def without_number(customer: str) -> list:
	"""Contacts a number can be added to. Not one an app user made: he could change the number afterwards."""
	return [c for c in contacts_of(customer) if by_office(c) and not any(c.numbers)]


def others_with(number: str, customer: str) -> list:
	"""Names of other customers with this number, however it is written there."""
	like = ["like", f"%{'%'.join(number[-10:])}%"]
	found = set(
		frappe.get_all(
			"Customer", {"mobile_no": like, "name": ["!=", customer]}, ["name", "mobile_no"], as_list=True
		)
	)
	rows = frappe.get_all("Contact Phone", {"phone": like, "parenttype": "Contact"}, ["parent", "phone"])
	rows += frappe.get_all("Contact", {"mobile_no": like}, ["name as parent", "mobile_no as phone"])
	contacts = {r.parent for r in rows if mobile(r.phone) == number}
	names = {name for name, saved in found if mobile(saved) == number}
	if contacts:
		names.update(
			frappe.get_all(
				"Dynamic Link",
				{"parenttype": "Contact", "parent": ["in", list(contacts)], "link_doctype": "Customer"},
				pluck="link_name",
			)
		)
	names.discard(customer)
	if not names:
		return []
	return sorted(frappe.get_all("Customer", {"name": ["in", list(names)]}, pluck="customer_name"))


@frappe.whitelist(methods=["POST"])
def decide(name: str, approve: int | str, mobile: str = "", contact: str = "", reason: str = ""):
	"""`mobile` is the number that was on the screen: nobody approves one he has not seen."""
	frappe.only_for(APPROVERS)
	doc = waiting(name)
	doc.check_permission("write")
	if not may_decide(doc):
		frappe.throw(_("You asked for this yourself. Someone else has to decide."), frappe.PermissionError)
	if not cint(approve):
		if not (reason or "").strip():
			frappe.throw(_("Enter the reason, the sales person sees it."))
		return close(doc, REJECTED, reason=reason.strip())
	if mobile != doc.mobile:
		frappe.throw(_("The number was changed meanwhile. Load the page again and check it."))
	close(doc, APPROVED, contact=save_contact(doc, contact))


def save_contact(doc, name: str) -> str:
	"""The customer's contact with this number: a new one, or one of its contacts that has none."""
	number = checked(doc.mobile)
	known = contacts_of(doc.customer)
	for c in known:
		if by_office(c) and mobile(number) in map(mobile, c.numbers):
			return c.name  # the office has added it meanwhile
	if name:
		if name not in {c.name for c in without_number(doc.customer)}:
			frappe.throw(_("Choose a contact of this customer that has no number."))
		contact = frappe.get_doc("Contact", name, for_update=True)
	else:
		contact = frappe.new_doc("Contact")
		contact.first_name = doc.person
		contact.append("links", {"link_doctype": "Customer", "link_name": doc.customer})
	if doc.designation and contact.meta.has_field("designation") and not contact.get("designation"):
		contact.designation = doc.designation
	contact.append("phone_nos", {"phone": number, "is_primary_mobile_no": 1})

	customer = frappe.get_doc("Customer", doc.customer, for_update=True)
	first = not customer.customer_primary_contact and not any(
		c.is_primary_contact for c in known if by_office(c)
	)
	if first:
		contact.is_primary_contact = 1
	# The right to do this is the approval, checked above.
	contact.save(ignore_permissions=True)
	if first:
		values = {"customer_primary_contact": contact.name}
		if not customer.mobile_no:
			values["mobile_no"] = contact.mobile_no
		customer.db_set(values)
	return contact.name
