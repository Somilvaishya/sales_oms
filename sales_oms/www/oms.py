import frappe

from sales_oms import login, quick
from sales_oms.features import for_page

no_cache = 1


def get_context(context):
	context.no_cache = 1
	context.csrf_token = "" if frappe.session.user == "Guest" else frappe.sessions.get_csrf_token()
	frappe.db.commit()
	context.user = frappe.session.user
	# Shown also to a logged-in user: the login screen comes back when the session ends.
	context.login = login.options()
	context.quick = quick.for_page()
	context.features = for_page()
