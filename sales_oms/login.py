"""How people log in to the app: the same ways the ERP's own login page offers.

- Each enabled Social Login Key that the ERP's login page shows becomes a button.
- The username and password form shows unless System Settings turns it off
  (Disable Username/Password Login).
"""

import frappe
from frappe import _
from frappe.utils import cint
from frappe.utils.oauth import get_oauth2_authorize_url
from frappe.utils.password import get_decrypted_password

APP_PATH = "/oms"


def options() -> dict:
	"""{"password": bool, "providers": [{"name", "label", "icon"}]}, as the ERP's login page decides them
	(frappe/www/login.py): a key needs a client id, a base URL and a client secret to be shown."""
	providers = []
	for key in frappe.get_all(
		"Social Login Key",
		filters={"enable_social_login": 1},
		fields=["name", "provider_name", "client_id", "base_url", "icon"],
		order_by="name",
	):
		if not (key.client_id and key.base_url):
			continue
		if not get_decrypted_password("Social Login Key", key.name, "client_secret", raise_exception=False):
			continue
		# A Custom provider's icon is an icon name, not a picture: such a button shows its name only.
		icon = key.icon if key.icon and key.provider_name != "Custom" else None
		providers.append({"name": key.name, "label": key.provider_name, "icon": icon})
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
	frappe.local.response["location"] = get_oauth2_authorize_url(provider, APP_PATH)
