import frappe

from sales_oms.install import ROLE
from sales_oms.scope import my_customers

# Anyone holding one of these already works with Sales Orders in Desk; leave them as they are.
OFFICE_ROLES = {"System Manager", "Sales User", "Sales Manager", "Accounts User", "Accounts Manager"}

# What "no objection" looks like: v16 needs True, while on v15 True would also silence
# the rules of the hooks after this one.
ALLOW = True if int(frappe.__version__.split(".")[0]) >= 16 else None


def app_only(user: str):
	"""True for a user who works with orders through this app alone."""
	roles = set(frappe.get_roles(user))
	return user != "Administrator" and ROLE in roles and not roles & OFFICE_ROLES


def customers_of_app_user(user: str | None):
	"""The customers an app-only user is limited to; None for everyone else."""
	user = user or frappe.session.user
	return my_customers(user) if app_only(user) else None


def condition(column: str, user: str | None):
	mine = customers_of_app_user(user)
	if mine is None:
		return ""
	if not mine:
		return "1=0"
	return f"{column} in ({', '.join(frappe.db.escape(name) for name in sorted(mine))})"


def customer_query(user=None, doctype=None):
	return condition("`tabCustomer`.name", user)


def sales_order_query(user=None, doctype=None):
	return condition("`tabSales Order`.customer", user)


def customer(doc, ptype=None, user=None, debug=False):
	mine = customers_of_app_user(user)
	return ALLOW if mine is None or not doc.get("name") or doc.name in mine else False


def sales_order(doc, ptype=None, user=None, debug=False):
	"""A user whose only order role is the app's sees their own customers' orders and may
	change app drafts, nothing else. This also covers the generic REST API."""
	user = user or frappe.session.user
	if not app_only(user):
		return ALLOW
	if doc.get("customer") and doc.get("customer") not in my_customers(user):
		return False
	if ptype in (None, "read", "select", "print", "report", "export", "email", "share"):
		return ALLOW
	return ALLOW if doc.get("oms_client_uuid") and doc.docstatus == 0 else False
