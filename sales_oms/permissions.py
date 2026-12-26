import frappe

from sales_oms.install import ROLE

# Anyone holding one of these already works with Sales Orders in Desk; leave them as they are.
OFFICE_ROLES = {"System Manager", "Sales User", "Sales Manager", "Accounts User", "Accounts Manager"}

# What "no objection" looks like: v16 needs True, while on v15 True would also silence
# the rules of the hooks after this one.
ALLOW = True if int(frappe.__version__.split(".")[0]) >= 16 else None


def sales_order(doc, ptype=None, user=None, debug=False):
	"""A user whose only order role is the app's may change app drafts, nothing else.
	This also covers the generic REST API, not just the app's own methods."""
	if ptype in (None, "read", "select", "print", "report", "export", "email", "share"):
		return ALLOW
	user = user or frappe.session.user
	roles = set(frappe.get_roles(user))
	if user == "Administrator" or ROLE not in roles or roles & OFFICE_ROLES:
		return ALLOW
	return ALLOW if doc.get("oms_client_uuid") and doc.docstatus == 0 else False
