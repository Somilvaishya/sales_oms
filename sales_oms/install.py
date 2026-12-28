import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.permissions import add_permission, update_permission_property

ROLE = "OMS User"


def after_install():
	setup_fields()
	setup_role()


def setup_fields():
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
				dict(
					fieldname="oms_order",
					label="This order is from OMS",
					fieldtype="Check",
					read_only=1,
					no_copy=1,
					print_hide=1,
					insert_after="oms_client_uuid",
				),
				dict(
					fieldname="oms_discount_status",
					label="Sales Person's Discount",
					fieldtype="Select",
					options="\nPending Approval\nApproved\nRejected",
					read_only=1,
					no_copy=1,
					print_hide=1,
					in_standard_filter=1,
					depends_on="oms_discount_status",
					insert_after="oms_order",
				),
				dict(
					fieldname="oms_discount_by",
					label="Discount Decided By",
					fieldtype="Link",
					options="User",
					read_only=1,
					no_copy=1,
					print_hide=1,
					depends_on="oms_discount_by",
					insert_after="oms_discount_status",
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
				# Which tablet order a line came from, when it joined another order's draft.
				dict(
					fieldname="oms_source_id",
					label="OMS Source ID",
					fieldtype="Data",
					hidden=1,
					read_only=1,
					no_copy=1,
					print_hide=1,
					insert_after="oms_delivery_remarks",
				),
				dict(
					fieldname="oms_discount",
					label="Discount Asked in OMS (%)",
					fieldtype="Percent",
					read_only=1,
					no_copy=1,
					print_hide=1,
					depends_on="oms_discount",
					insert_after="oms_source_id",
				),
			],
			"Sales Person": [
				dict(
					fieldname="oms_user",
					label="OMS User",
					fieldtype="Link",
					options="User",
					insert_after="employee",
					description="This user sees the customers of this Sales Person in the order app.",
				),
			],
		}
	)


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

	# v15 checks the receivable account while an order is saved. "Select" without "read"
	# satisfies it and keeps the chart of accounts closed to the app user.
	if int(frappe.__version__.split(".")[0]) < 16:
		add_permission("Account", ROLE, 0)
		update_permission_property("Account", ROLE, 0, "select", 1)
		update_permission_property("Account", ROLE, 0, "read", 0)
