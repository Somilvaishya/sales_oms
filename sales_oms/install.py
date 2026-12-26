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
	setup_print_format()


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


def setup_print_format():
	name = "OMS Sales Order"
	if frappe.db.exists("Print Format", name):
		frappe.db.set_value("Print Format", name, "html", PRINT_HTML)
		return
	frappe.get_doc(
		{
			"doctype": "Print Format",
			"name": name,
			"doc_type": "Sales Order",
			"module": "Sales OMS",
			"standard": "No",
			"custom_format": 1,
			"print_format_type": "Jinja",
			"html": PRINT_HTML,
		}
	).insert(ignore_permissions=True)


PRINT_HTML = """
<style>
.oms table { width: 100%; border-collapse: collapse; font-size: 12px; }
.oms th, .oms td { border: 1px solid #444; padding: 5px 6px; vertical-align: top; }
.oms .num { text-align: right; }
</style>
<div class="oms">
  <h3 style="margin:0">{{ doc.company | e }}</h3>
  <h4 style="margin:4px 0 10px">SALES ORDER</h4>
  <table style="margin-bottom:8px"><tr>
    <td style="width:60%"><b>{{ doc.customer_name | e }}</b><br>{{ doc.address_display or "" }}</td>
    <td>Order: <b>{{ doc.name }}</b><br>Date: {{ doc.get_formatted("transaction_date") }}<br>
      Delivery: {{ doc.get_formatted("delivery_date") }}</td>
  </tr></table>
  <table>
    <thead><tr><th>#</th><th>Item</th><th>Delivery Remarks</th><th class="num">Qty</th><th>Unit</th></tr></thead>
    <tbody>
    {% for row in doc.items %}
      <tr><td>{{ row.idx }}</td><td>{{ row.item_name | e }}<br><small>{{ row.item_code | e }}</small></td>
      <td>{{ (row.oms_delivery_remarks or "") | e }}</td><td class="num">{{ row.get_formatted("qty") }}</td><td>{{ row.uom | e }}</td></tr>
    {% endfor %}
    </tbody>
  </table>
</div>
"""
