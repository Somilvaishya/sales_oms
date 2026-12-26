import frappe

no_cache = 1


def get_context(context):
	context.no_cache = 1
	context.csrf_token = "" if frappe.session.user == "Guest" else frappe.sessions.get_csrf_token()
	frappe.db.commit()
	context.user = frappe.session.user
