from frappe.model.document import Document


class OMSQuickLogin(Document):
	"""One user's PIN on one tablet (sales_oms/quick.py). Delete it to stop that PIN."""
