import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint


class OMSSettings(Document):
	def validate(self):
		if self.sync_seconds and cint(self.sync_seconds) < 5:
			frappe.throw(_("Sync interval must be at least 5 seconds."))

		if self.cost_center:
			branch = frappe.db.get_value(
				"Cost Center", self.cost_center, ["company", "is_group", "disabled"], as_dict=True
			)
			if branch.company != self.company or branch.is_group or branch.disabled:
				frappe.throw(
					_("Default Cost Center: choose an enabled one of {0} that is not a group.").format(
						self.company
					)
				)

		from sales_oms import whatsapp

		whatsapp.check_settings(self)

		seen = set()
		for row in self.items:
			if row.item_code in seen:
				frappe.throw(_("Row {0}: item {1} is listed twice.").format(row.idx, row.item_code))
			seen.add(row.item_code)
