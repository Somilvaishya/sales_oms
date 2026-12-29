"""The draft order or the party ledger as a PDF on WhatsApp, sent by the Excom app. Only there when Excom is installed
and OMS Settings name an account and an approved template.

It goes to a mobile number ERPNext has for the party, or to the sender's own, never to a typed one: a ledger sent to
a wrong number cannot be taken back. Every send is kept in OMS WhatsApp Log, with the PDF as a private file; Excom
uploads it to WhatsApp, no link to it exists.

Excom's send_transactional() is not used: it writes to the main number of the person it knows by the number it is
given, which can be another one. send_template_message() writes to exactly the number it gets."""

import frappe
from frappe import _
from frappe.utils import add_to_date, flt, fmt_money, formatdate, now_datetime, time_diff_in_seconds

from sales_oms import contacts, discount, ledger, prints
from sales_oms.api import UUID, guard
from sales_oms.phone import grouped, mobile, party_numbers
from sales_oms.scope import check_customer

LOG = "OMS WhatsApp Log"
ORDER, LEDGER = "order", "ledger"
LABEL = {ORDER: "Draft Order", LEDGER: "Party Ledger"}
FIELD = {ORDER: "whatsapp_order_template", LEDGER: "whatsapp_ledger_template"}
# What a template can say: {{party}} by name, or {{1}}, {{2}}... in this order.
VARIABLES = {
	ORDER: ("party", "order", "amount", "delivery", "sender", "company"),
	LEDGER: ("party", "period", "sender", "company"),
}
PER_HOUR = 30
TWICE = 120  # seconds in which the same document does not go to the same number again
LOST = 300  # seconds after which a send without a result is given up
UNCLEAR = "WhatsApp did not answer. It may have arrived: ask before you send it again."
NOT_TAKEN = "WhatsApp did not take it. Try again later or ask the office."


# ---- Excom: everything this file needs of it
def installed() -> bool:
	return "excom" in frappe.get_installed_apps()


def accounts() -> list:
	return frappe.get_all("Excom Channel Account", {"channel": "whatsapp", "status": "Active"}, pluck="name")


def templates(account: str) -> list:
	"""(name, status) of all templates of this account."""
	linked = frappe.get_all(
		"WhatsApp Template Linked Account", {"channel_account": account}, pluck="parent", distinct=True
	)
	either = {"whatsapp_account": account, "name": ["in", linked or [""]]}
	return frappe.get_all(
		"WhatsApp Templates",
		or_filters=either,
		fields=["name", "status"],
		order_by="name",
		limit_page_length=0,
	)


def approved(account: str) -> list:
	"""Names of the templates of this account that Meta approved."""
	return [row.name for row in templates(account) if row.status == "APPROVED"]


def template(name: str):
	return frappe.get_cached_doc("WhatsApp Templates", name)


def placeholders(doc) -> list:
	from excom.excom.whatsapp_template_utils import ordered_placeholder_names

	return ordered_placeholder_names(doc.template or "")


def needs_more(doc) -> bool:
	from excom.excom.services.whatsapp_template_types import needs_extras

	return needs_extras(doc) or any(b.url_type == "Dynamic" for b in doc.get("buttons") or [])


def preview(doc, values: list) -> str:
	from excom.excom.api.chat import _build_template_preview

	return _build_template_preview(doc, values)


def deliver(kind: str, log, name: str, values: list, file_url: str) -> tuple[str, str, str]:
	"""(status, reason, message id). Failed means that it certainly did not leave."""
	from excom.excom.api.chat import _build_template_components
	from excom.excom.doctype.omni_identity.omni_identity import resolve_identity_internal
	from excom.excom.services.outbound import _record_message
	from excom.excom.services.whatsapp_errors import ExcomConsentError
	from excom.excom.services.whatsapp_service import send_template_message

	doc = template(name)
	number = mobile(log.number)
	account = frappe.get_doc("Excom Channel Account", frappe.get_cached_doc("OMS Settings").whatsapp_account)
	# Uploads the PDF. A private file is never made public: without the upload this ends here.
	components = _build_template_components(doc, values, file_url, account=account)
	person = resolve_identity_internal(
		phone=number, channel="whatsapp", channel_user_id=number, display_name=log.recipient
	)
	try:
		sent = send_template_message(
			account=account,
			to=number,
			template_name=doc.actual_name or doc.template_name,
			language_code=doc.language_code or "en_US",
			components=components,
			identity=person,
		)
	except ExcomConsentError:
		return "Failed", _("This number does not want WhatsApp messages from us."), ""
	except Exception as error:
		frappe.log_error("OMS WhatsApp: not sent")
		if may_have_left(error):
			return "Unclear", _(UNCLEAR), ""
		return "Failed", _(NOT_TAKEN), ""
	message_id = sent.get("provider_message_id") or ""
	_record_message(
		identity=person,
		channel="whatsapp",
		account_name=account.name,
		content_text=preview(doc, values),
		message_type="Template",
		provider_message_id=message_id,
		delivery_status=sent.get("status") or "Sent",
		template_name=name,
		media_file=file_url,
		purpose=f"sales_oms_{kind}",
		reference=("Customer", log.customer),  # a link to the draft would keep it from being removed
	)
	return "Sent", "", message_id


def may_have_left(error: Exception) -> bool:
	"""No answer after the message was handed over is not a refusal: it can still arrive."""
	import requests

	cause = error.__cause__
	if not isinstance(cause, requests.RequestException):
		return False  # WhatsApp answered and refused, or it stopped before
	if isinstance(cause, requests.ConnectTimeout | requests.exceptions.ProxyError):
		return False
	return "NewConnectionError" not in repr(cause)


def message_state(message_id: str):
	return frappe.db.get_value(
		"Excom Message",
		{"provider_message_id": message_id},
		["delivery_status", "failure_reason"],
		as_dict=True,
	)


# ---- settings
def unfit(kind: str, name: str) -> str:
	"""Why this approved template cannot carry the document, or empty."""
	doc = template(name)
	names = placeholders(doc)
	known = VARIABLES[kind]
	if (doc.header_type or "").upper() != "DOCUMENT":
		return _("its header is not a document")
	if needs_more(doc):
		return _("it needs a link, code or offer that the order app does not have")
	if names != [str(i + 1) for i in range(len(names))] and not set(names) <= set(known):
		return _("it has other variables than {0}").format(", ".join(known))
	if len(names) > len(known):
		return _("it has more than {0} variables").format(len(known))
	# {{1}} and {{2}} fit both documents: the wording tells them apart.
	says_draft = "order" in names or any(w in (doc.template or "").lower() for w in ("draft", "ड्राफ्ट"))
	if kind == ORDER and not says_draft:
		return _("it does not say that the order is a draft")
	if kind == LEDGER and says_draft:
		return _("it is about a draft order")
	return ""


@frappe.whitelist()
def get_choices():
	"""For the form of OMS Settings."""
	frappe.only_for("System Manager")
	if not installed():
		return None
	found = {}
	for account in accounts():
		rows = templates(account)
		found[account] = {"total": len(rows), "why": {}}
		for kind in LABEL:
			why = {row.name: not_offered(kind, row) for row in rows}
			found[account][kind] = [name for name, reason in why.items() if not reason]
			found[account]["why"][kind] = [[name, reason] for name, reason in why.items() if reason]
	return found


def not_offered(kind: str, row) -> str:
	if row.status != "APPROVED":
		return _("Meta has not approved it (status: {0})").format(row.status or _("not sent"))
	return unfit(kind, row.name)


def check_settings(doc):
	"""Only when something of it changed: a template Meta pauses later must not lock the other settings."""
	fields = ("whatsapp_account", *FIELD.values())
	if not installed() or not any(doc.has_value_changed(f) for f in fields):
		return
	account = doc.whatsapp_account
	if not account:
		for field in FIELD.values():
			doc.set(field, "")
		return
	if account not in accounts():
		frappe.throw(_("{0} is not an active WhatsApp account in Excom.").format(account))
	names = approved(account)
	for kind, field in FIELD.items():
		name = doc.get(field)
		if not name:
			continue
		if name not in names:
			frappe.throw(_("{0} is not an approved template of {1}.").format(name, account))
		if why := unfit(kind, name):
			frappe.throw(_("Template {0} does not fit: {1}.").format(name, why))


def offered() -> dict:
	"""{order, ledger}: what can be sent on this site now. The app opens also when Excom has changed or is broken."""
	try:
		return check_offered()
	except Exception:
		frappe.log_error("OMS WhatsApp: not offered", defer_insert=True)
		return {ORDER: False, LEDGER: False}


def check_offered() -> dict:
	none = {ORDER: False, LEDGER: False}
	conf = frappe.get_cached_doc("OMS Settings")
	if not conf.get("whatsapp_account") or not installed() or conf.whatsapp_account not in accounts():
		return none
	names = approved(conf.whatsapp_account)
	found = {k: conf.get(f) in names and not unfit(k, conf.get(f)) for k, f in FIELD.items()}
	found[LEDGER] = found[LEDGER] and ledger.available()
	return found


# ---- what is sent
def prepare(kind: str, key: str, year: str):
	"""The document after all checks: its party, the values for the message and `make` for (file name, PDF)."""
	guard()
	if kind not in LABEL:
		frappe.throw(_("Choose the order or the ledger."))
	sender = frappe.utils.get_fullname(frappe.session.user)
	if kind == LEDGER:
		ledger.check(key)
		period = ledger.periods(ledger.settings().company).get(year) if year in ledger.YEARS else None
		if not period:
			frappe.throw(_("Choose the current or the previous fiscal year."))
		days = f"{formatdate(period[1])} to {formatdate(period[2])}"
		found = frappe._dict(customer=key, period=days, title=_("Ledger {0}").format(days), blocked="")
		found.says = {"period": days, "company": ledger.settings().company}
		found.make = lambda: ledger.statement(key, year)
	else:
		doc = frappe.get_doc("Sales Order", key)
		doc.check_permission("print")
		check_customer(doc.customer)
		if not doc.oms_client_uuid:
			frappe.throw(_("This order was not made in the order app."))
		if doc.docstatus != 0:
			frappe.throw(_("Order {0} is not a draft any more. The office sends it.").format(key))
		found = frappe._dict(
			customer=doc.customer,
			sales_order=key,
			modified=str(doc.modified),
			created=doc.creation,
			blocked="",
		)
		found.title = _("Draft order {0}").format(key)
		if doc.oms_discount_status == discount.PENDING:
			found.blocked = _("Accounts must approve the discount of this order first. Then you can send it.")
		found.says = {
			"order": f"{key} (DRAFT)",
			"amount": fmt_money(flt(doc.rounded_total) or doc.grand_total, currency=doc.currency),
			"delivery": formatdate(doc.delivery_date),
			"company": doc.company,
		}
		found.make = lambda: (f"Draft {key}.pdf".replace("/", "-"), prints.order_pdf(key))
	if not offered()[kind]:
		frappe.throw(_("Sending this on WhatsApp is not set up."))
	found.party = frappe.db.get_value("Customer", found.customer, "customer_name")
	found.says |= {"party": found.party, "sender": sender}
	return found


def message(kind: str, found) -> tuple[str, list]:
	"""(template, its values in the order they appear). WhatsApp refuses line breaks and long gaps in a value."""
	name = frappe.get_cached_doc("OMS Settings").get(FIELD[kind])
	values = []
	for place in placeholders(template(name)):
		value = found.says[VARIABLES[kind][int(place) - 1] if place.isdigit() else place]
		values.append(" ".join(str(value or "-").split()))
	return name, values


def own_number() -> str:
	user = frappe.session.user
	saved = frappe.get_all("Employee", {"user_id": user, "status": "Active"}, pluck="cell_number")
	saved.append(frappe.db.get_value("User", user, "mobile_no"))
	return next((good for number in saved if (good := mobile(number))), "")


@frappe.whitelist()
def get_options(document: str, key: str, year: str = ""):
	"""All the sheet shows before anything is sent."""
	found = prepare(document, key, year)
	name, values = message(document, found)
	numbers, unusable = party_numbers(found.customer)
	me = own_number()
	request = contacts.latest(found.customer)
	if numbers and request and request.status != contacts.APPROVED:
		request = None  # the office has added a number itself
	return {
		"party": found.party,
		"customer": found.customer,
		"title": found.title,
		"years": list(ledger.periods(ledger.settings().company)) if document == LEDGER else [],
		"message": preview(template(name), values),
		"modified": found.modified,
		"blocked": found.blocked,
		"recipients": numbers,
		"unusable": unusable,
		"request": request,
		"me": {"number": me, "shown": grouped(me)} if me else None,
		"sent": earlier(document, found),
	}


def earlier(kind: str, found) -> list:
	"""The last sends of this very document, so that nobody sends it again without knowing."""
	# ERPNext gives the number of a removed draft to the next one.
	since = {"sent_on": [">=", found.created]}
	same = {"sales_order": found.sales_order, **since} if kind == ORDER else {"period": found.period}
	names = frappe.get_all(
		LOG,
		{"customer": found.customer, "document": LABEL[kind], **same},
		pluck="name",
		order_by="sent_on desc",
		limit=3,
	)
	return [state(frappe.get_doc(LOG, name)) for name in names]


# ---- sending
@frappe.whitelist(methods=["POST"])
def send(document: str, key: str, recipient: str, request_id: str, year: str = "", modified: str = ""):
	"""`recipient` is one of the numbers get_options gave, or "me". Safe to repeat: `request_id` is one send."""
	guard()
	if not UUID.fullmatch(str(request_id or "")):
		frappe.throw(_("This could not be read. Open it again."))
	if done := again(request_id):
		return done
	found = prepare(document, key, year)
	if found.blocked:
		frappe.throw(found.blocked)
	if found.modified and found.modified != modified:
		frappe.throw(_("The order was changed meanwhile. Open it again and check it."))
	if recipient == "me":
		number, person = own_number(), frappe.utils.get_fullname(frappe.session.user)
	else:
		saved = {n["number"]: n for n in party_numbers(found.customer)[0]}
		number = recipient if recipient in saved else ""
		person = number and (saved[number]["name"] or found.party)
	if not number:
		frappe.throw(_("This is not a saved mobile number of this party."))
	since = add_to_date(now_datetime(), hours=-1)
	if frappe.db.count(LOG, {"sent_by": frappe.session.user, "sent_on": [">", since]}) >= PER_HOUR:
		frappe.throw(_("You have sent {0} messages in one hour. Try again later.").format(PER_HOUR))

	filename, pdf = found.make()
	log = frappe.new_doc(LOG)
	log.update(
		{
			"customer": found.customer,
			"document": LABEL[document],
			"sales_order": found.sales_order,
			"period": found.period,
			"version": found.modified,
			"recipient": person,
			"number": grouped(number),
			"to_self": recipient == "me",
			"sent_by": frappe.session.user,
			"sent_on": now_datetime(),
			"status": "Sending",
			"request_id": request_id,
		}
	)
	# Two tablets, or the sheet opened twice: one after the other, and the second sees the first. Making the PDF took
	# seconds: a new transaction, so that this one does not go by what was there before.
	frappe.db.commit()
	frappe.db.get_value("Customer", found.customer, "name", for_update=True)
	just_now = {
		"customer": log.customer,
		"document": log.document,
		"sales_order": log.sales_order or ["is", "not set"],
		"period": log.period or ["is", "not set"],
		"version": log.version or ["is", "not set"],
		"number": log.number,
		"status": ["!=", "Failed"],
		"request_id": ["!=", request_id],
		"sent_on": [">", add_to_date(now_datetime(), seconds=-TWICE)],
	}
	if frappe.db.get_value(LOG, just_now, "name", for_update=True):
		frappe.throw(
			_("This was sent to {0} a moment ago. Wait two minutes to send it again.").format(log.number)
		)
	try:
		log.insert(ignore_permissions=True)
	except frappe.UniqueValidationError:
		frappe.db.rollback()  # the same tap arrived twice at once
		frappe.clear_messages()
		return again(request_id)
	attached = frappe.new_doc("File")
	attached.update(
		{
			"file_name": filename,
			"content": pdf,
			"is_private": 1,
			"attached_to_doctype": LOG,
			"attached_to_name": log.name,
		}
	)
	attached.insert(ignore_permissions=True)
	name, values = message(document, found)
	# A message cannot be rolled back: its record has to be there before it leaves.
	frappe.db.commit()
	try:
		status, reason, message_id = deliver(document, log, name, values, attached.file_url)
	except Exception:
		frappe.log_error("OMS WhatsApp: not sent")
		status, reason, message_id = "Failed", _(NOT_TAKEN), ""
	frappe.clear_messages()  # Excom's own words are for the office, in the Error Log
	log.db_set({"status": status, "reason": reason, "message_id": message_id})
	return state(log)


def again(request_id: str) -> dict | None:
	name = frappe.db.get_value(LOG, {"request_id": request_id, "sent_by": frappe.session.user})
	return state(frappe.get_doc(LOG, name)) if name else None


@frappe.whitelist()
def get_status(request_id: str):
	"""False when nothing with this id was sent."""
	guard()
	return again(request_id) or False


def state(log) -> dict:
	"""How far it got, as Excom knows it now."""
	if log.status == "Sending" and time_diff_in_seconds(now_datetime(), log.sent_on) > LOST:
		log.db_set({"status": "Unclear", "reason": UNCLEAR})  # the server stopped in between
	if log.message_id and log.status in ("Sent", "Delivered") and installed():
		known = message_state(log.message_id)
		if (
			known
			and known.delivery_status in ("Delivered", "Read", "Failed")
			and known.delivery_status != log.status
		):
			log.db_set({"status": known.delivery_status, "reason": known.failure_reason or ""})
	return {
		"status": log.status,
		"reason": log.reason or "",
		"recipient": log.recipient,
		"number": log.number,
		"on": str(log.sent_on),
		"document": log.document,
		"by": frappe.utils.get_fullname(log.sent_by),
	}
