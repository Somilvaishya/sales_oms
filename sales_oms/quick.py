"""Quick login on a shared tablet: the ERP login once, then a name and a 4-digit PIN.

- A PIN belongs to one user on one tablet. The tablet is known by a random cookie no script can read;
  only its hash is stored here.
- It can be set only shortly after a full login in the same session: with the ERP password, or through Keycloak
  from this app, which then asks for the password (login.py). No other login counts.
- It stops after 5 wrong tries, after some days, when the password changes and when the user is disabled or gets
  an office role. The next ERP login on that tablet makes it work again.
- Only for users who work through this app alone (permissions.app_only), never for the office."""

import hashlib
import hmac
import re
import secrets

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import add_days, cint, get_datetime, now_datetime
from frappe.utils.password import get_encryption_key, passlibctx

from sales_oms.api import same_user
from sales_oms.install import ROLE
from sales_oms.login import by_keycloak, full_login
from sales_oms.permissions import OFFICE_ROLES, app_only

DOCTYPE = "OMS Quick Login"
COOKIE = "oms_tablet"
COOKIE_SECONDS = 365 * 24 * 60 * 60
MAX_FAILURES = 5
SETUP_SECONDS = 15 * 60
FIELDS = ["name", "user", "pin_hash", "password_mark", "password_on", "failures"]


def sha(text: str) -> str:
	return hashlib.sha256(text.encode()).hexdigest()


def tablet() -> str | None:
	request = getattr(frappe.local, "request", None)
	secret = request.cookies.get(COOKIE) if request else None
	return sha(secret) if secret and re.fullmatch(r"[\w-]{43}", secret) else None


def settings():
	return frappe.get_cached_doc("OMS Settings")


def eligible(user: str) -> bool:
	return bool(
		user not in ("Guest", "Administrator")
		and cint(settings().quick_login)
		and frappe.db.get_value("User", user, "enabled")
		and app_only(user)
	)


def why_not(user: str) -> str:
	"""Shown to a logged-in user who cannot have a PIN."""
	if not cint(settings().quick_login):
		return _("PIN login is switched off in OMS Settings.")
	if user == "Administrator":
		return _("Administrator cannot have a PIN.")
	roles = set(frappe.get_roles(user))
	if office := sorted(roles & OFFICE_ROLES):
		return _("No PIN: your ERP user has the role {0}. PINs are only for order app users.").format(
			", ".join(office)
		)
	if ROLE not in roles:
		return _("No PIN: your ERP user does not have the role {0}.").format(ROLE)
	if not full_login():
		return _("No PIN: this ERP offers no login that asks for a password.")
	return ""


def password_mark(user: str) -> str:
	"""Changes when the user's password does. Empty for a user who has none (social login)."""
	auth = frappe.qb.Table("__Auth")
	row = (
		frappe.qb.from_(auth)
		.select(auth.password)
		.where((auth.doctype == "User") & (auth.name == user) & (auth.fieldname == "password"))
	).run()
	return sha(row[0][0]) if row and row[0][0] else ""


def works(row) -> bool:
	days = cint(settings().pin_days) or 7
	return bool(
		eligible(row.user)
		and cint(row.failures) < MAX_FAILURES
		and row.password_on
		and get_datetime(row.password_on) > add_days(now_datetime(), -days)
		and row.password_mark == password_mark(row.user)
	)


def scrambled(pin: str, row_name: str, tablet_id: str) -> str:
	"""With the site's own key mixed in: four digits alone could be guessed from a copy of the database."""
	return hmac.new(
		get_encryption_key().encode(), f"{tablet_id}:{row_name}:{pin}".encode(), "sha256"
	).hexdigest()


def just_logged_in_key() -> str:
	return f"oms_full_login:{sha(frappe.session.sid)}"


def for_page() -> dict:
	"""What the app needs to draw the names, the lock and the menu."""
	user = frappe.session.user
	tablet_id = tablet()
	rows = frappe.get_all(DOCTYPE, {"tablet": tablet_id}, FIELDS) if tablet_id else []
	people = [
		{"id": row.name, "name": frappe.get_cached_value("User", row.user, "full_name"), "ready": works(row)}
		for row in rows
		if eligible(row.user)
	]
	can = eligible(user)
	why = "" if user == "Guest" else why_not(user)
	return {
		"people": sorted(people, key=lambda p: p["name"].lower()),
		"name": "" if user == "Guest" else frappe.get_cached_value("User", user, "full_name"),
		"allowed": can and not why,
		"why": why,
		"mine": can and any(row.user == user for row in rows),
		"can_set": can and bool(frappe.cache.get_value(just_logged_in_key(), expires=True)),
		"idle_minutes": cint(settings().idle_minutes),
	}


def by_password(login_manager) -> bool:
	"""Frappe checks a password while it sets up the request, on the login path only. Every login_as(), of this app's
	PIN, of another app's or of a social login, comes later, when the login manager is complete and has `resume`."""
	request = getattr(frappe.local, "request", None)
	return bool(
		request
		and (request.path == "/api/method/login" or frappe.form_dict.get("cmd") == "login")
		and login_manager
		and not hasattr(login_manager, "resume")
	)


def after_login(login_manager=None):
	"""Hook, on every new session. A full login renews this user's PIN on this tablet."""
	user = frappe.session.user
	if user == "Guest" or not (by_password(login_manager) or by_keycloak()):
		return
	if not app_only(user):
		return
	frappe.cache.set_value(just_logged_in_key(), 1, expires_in_sec=SETUP_SECONDS)
	if tablet_id := tablet():
		frappe.db.set_value(
			DOCTYPE,
			{"user": user, "tablet": tablet_id},
			{"failures": 0, "password_on": now_datetime(), "password_mark": password_mark(user)},
		)


@frappe.whitelist(methods=["POST"])
def set_pin(pin: str):
	same_user()
	user = frappe.session.user
	if not eligible(user):
		frappe.throw(_("Quick login is not available for this user."), frappe.PermissionError)
	if frappe.session.data.get("impersonated_by") or not frappe.cache.get_value(
		just_logged_in_key(), expires=True
	):
		way = full_login()
		if way == "password":
			frappe.throw(_("Log in with your password again to set a PIN."))
		frappe.throw(_("Log in with {0} again to set a PIN.").format(way))
	pin = str(pin)
	if not re.fullmatch(r"[0-9]{4}", pin):
		frappe.throw(_("The PIN must be 4 digits."))
	if len(set(pin)) == 1 or pin in "0123456789" or pin in "9876543210":
		frappe.throw(_("This PIN is too easy to guess. Choose another one."))

	tablet_id = tablet()
	if not tablet_id:
		secret = secrets.token_urlsafe(32)
		tablet_id = sha(secret)
		frappe.local.cookie_manager.set_cookie(COOKIE, secret, httponly=True, max_age=COOKIE_SECONDS)
	name = frappe.db.get_value(DOCTYPE, {"user": user, "tablet": tablet_id})
	doc = frappe.get_doc(DOCTYPE, name) if name else frappe.new_doc(DOCTYPE)
	if not name:
		doc.update({"user": user, "tablet": tablet_id, "device": device()})
		doc.insert(ignore_permissions=True)  # its name goes into the hash
	doc.update(
		{
			"pin_hash": passlibctx.hash(scrambled(pin, doc.name, tablet_id)),
			"password_mark": password_mark(user),
			"password_on": now_datetime(),
			"failures": 0,
		}
	)
	doc.save(ignore_permissions=True)


def device() -> str:
	agent = frappe.get_request_header("User-Agent") or ""
	for word in ("iPad", "iPhone", "Android", "Macintosh", "Windows", "Linux"):
		if word in agent:
			return {"Macintosh": "Mac or iPad"}.get(word, word)
	return ""


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=60, seconds=60)
def login(person: str, pin: str):
	"""{"ok": 1}, or {"ok": 0, "left": tries left}. At 0 left the ERP password is needed."""
	if frappe.session.user != "Guest":
		frappe.throw(_("Log out first."))
	tablet_id = tablet()
	frappe.db.rollback()  # nothing is written yet; tries made at once must each see the count of the one before
	row = tablet_id and frappe.db.get_value(
		DOCTYPE, {"name": str(person), "tablet": tablet_id}, FIELDS, as_dict=True, for_update=True
	)
	if not row or not works(row):
		return {"ok": 0, "left": 0}
	if not passlibctx.verify(scrambled(str(pin)[:10], row.name, tablet_id), row.pin_hash):
		# Returned, not thrown: an error would undo the count.
		failures = cint(row.failures) + 1
		frappe.db.set_value(DOCTYPE, row.name, "failures", failures)
		return {"ok": 0, "left": MAX_FAILURES - failures}
	frappe.db.set_value(DOCTYPE, row.name, {"failures": 0, "last_used": now_datetime()})
	frappe.local.login_manager.login_as(row.user)
	return {"ok": 1}


@frappe.whitelist(methods=["POST"])
def forget():
	"""Take the user's own PIN off this tablet."""
	same_user()
	if tablet_id := tablet():
		frappe.db.delete(DOCTYPE, {"user": frappe.session.user, "tablet": tablet_id})
