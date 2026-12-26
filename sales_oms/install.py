import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.permissions import add_permission, update_permission_property

ROLE = "OMS User"


def after_install():
	create_custom_fields(
		{
			"Sales Order": [
				dict(
					fieldname="oms_client_uuid",
					label="OMS Order ID",
					fieldtype="Data",
					unique=1,
					read_only=1,
					no_copy=1,
					print_hide=1,
					insert_after="order_type",
				),
			],
			"Sales Order Item": [
				dict(
					fieldname="oms_delivery_remarks",
					label="Delivery Remarks",
					fieldtype="Small Text",
					in_list_view=1,
					insert_after="description",
				),
			],
		}
	)
	setup_role()


def setup_role():
	if not frappe.db.exists("Role", ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 0}).insert(
			ignore_permissions=True
		)

	# Deliberately no submit/cancel on Sales Order: the accounts team does that.
	rights = {"Sales Order": ["write", "create", "print"], "Customer": [], "Item": []}
	# GST details are filled from the tax template while the order is saved.
	rights["Sales Taxes and Charges Template"] = ["select"]
	for doctype, extra in rights.items():
		add_permission(doctype, ROLE, 0)
		for right in extra:
			update_permission_property(doctype, ROLE, 0, right, 1)
