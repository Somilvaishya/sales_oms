"""Who sees which customers: a salesperson's own ones, or all of them for the office."""

import frappe
from frappe import _

SEES_ALL = {"System Manager", "Accounts Manager", "Accounts User"}


def my_customers(user: str | None = None):
	"""The customers whose Sales Team has this user's Sales Person, or one below it.
	None means every customer."""
	user = user or frappe.session.user
	if user == "Administrator" or SEES_ALL & set(frappe.get_roles(user)):
		return None
	persons = set()
	for node in frappe.get_all("Sales Person", {"oms_user": user, "enabled": 1}, ["lft", "rgt"]):
		persons.update(
			frappe.get_all("Sales Person", {"lft": [">=", node.lft], "rgt": ["<=", node.rgt]}, pluck="name")
		)
	if not persons:
		return set()
	return set(
		frappe.get_all(
			"Sales Team",
			{"parenttype": "Customer", "sales_person": ["in", list(persons)]},
			pluck="parent",
		)
	)


def check_customer(customer: str):
	mine = my_customers()
	if mine is not None and customer not in mine:
		frappe.throw(_("Customer {0} is not assigned to you.").format(customer), frappe.PermissionError)
