from frappe.model.document import Document

from sales_oms import contacts


class OMSContactRequest(Document):
	def validate(self):
		contacts.validate(self)
