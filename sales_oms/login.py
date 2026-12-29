"""How people log in to the app: the same ways the ERP's own login page offers.

- Each enabled Social Login Key that the ERP's login page shows becomes a button.
- The username and password form shows unless System Settings turns it off
  (Disable Username/Password Login).
- Keycloak remembers who logged in last on a tablet and would let the next person in as them. A login begun
  here makes it ask for the password, so only such a login may set or unlock a PIN (quick.py).
"""

import hashlib
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

import frappe
from frappe import _
from frappe.utils import cint
from frappe.utils.oauth import get_oauth2_authorize_url
from frappe.utils.password import get_decrypted_password

APP_PATH = "/oms"
KEYCLOAK = "/protocol/openid-connect/auth"  # how the login address of every Keycloak ends
CALLBACK = "frappe.integrations.oauth2_logins."
STATE_SECONDS = 10 * 60


def options() -> dict:
	"""{"password": bool, "providers": [{"name", "label", "icon"}]}, as the ERP's login page decides them
	(frappe/www/login.py): a key needs a client id, a base URL and a client secret to be shown."""
	providers = []
	for key in frappe.get_all(
		"Social Login Key",
		filters={"enable_social_login": 1},
		fields=["name", "provider_name", "client_id", "base_url", "authorize_url", "icon"],
		order_by="name",
	):
		if not (key.client_id and key.base_url):
			continue
		if not get_decrypted_password("Social Login Key", key.name, "client_secret", raise_exception=False):
			continue
		# A Custom provider's icon is an icon name, not a picture: such a button shows its name only.
		icon = key.icon if key.icon and key.provider_name != "Custom" else None
		asks = (key.authorize_url or "").split("?")[0].endswith(KEYCLOAK)
		providers.append({"name": key.name, "label": key.provider_name, "icon": icon, "asks": asks})
	return {
		"password": not cint(frappe.get_system_settings("disable_user_pass_login")),
		"providers": providers,
	}


@frappe.whitelist(allow_guest=True, methods=["GET"])
def social(provider: str):
	"""Send the browser to the provider's login, coming back to the app. The provider's link is made
	here, when the button is tapped, because its one-time state lasts only ten minutes and the app
	page may have been opened (or cached) long before."""
	if provider not in {p["name"] for p in options()["providers"]}:
		frappe.throw(_("This login is not available."), frappe.PermissionError)
	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = ask_password(get_oauth2_authorize_url(provider, APP_PATH))


def state_key(state: str) -> str:
	return f"oms_social:{hashlib.sha256(state.encode()).hexdigest()}"


def ask_password(url: str) -> str:
	"""Keycloak's login address with the order to ask for the password, remembered for when it comes back."""
	parts = urlsplit(url)
	if not parts.path.endswith(KEYCLOAK):
		return url
	query = parse_qs(parts.query, keep_blank_values=True)
	query["prompt"] = ["login"]
	frappe.cache.set_value(state_key(query["state"][0]), 1, expires_in_sec=STATE_SECONDS)
	return urlunsplit(parts._replace(query=urlencode(query, doseq=True)))


def by_keycloak() -> bool:
	"""True while Frappe handles the answer to a login begun in ask_password(). Both the path and the command
	must be Frappe's own: with only one of them another app's login could be passed off as this. Once per login."""
	request = getattr(frappe.local, "request", None)
	state = frappe.form_dict.get("state")
	if not (
		request
		and request.path.startswith(f"/api/method/{CALLBACK}")
		and str(frappe.form_dict.get("cmd") or "").startswith(CALLBACK)
		and isinstance(state, str)
		and frappe.cache.get_value(state_key(state), expires=True)
	):
		return False
	frappe.cache.delete_value(state_key(state))
	return True


def full_login() -> str:
	"""What a PIN needs once: "password", the name of a provider that asks for it, or "" when there is none."""
	ways = options()
	if ways["password"]:
		return "password"
	return next((p["label"] for p in ways["providers"] if p["asks"]), "")
