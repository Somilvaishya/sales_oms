import frappe
from frappe import _
from frappe.model.document import Document

from sales_oms.voice import model


class OMSVoiceSettings(Document):
	def validate(self):
		key = self.get_password("sarvam_key", raise_exception=False)
		# Also when it is ours already: a new key has to reach it.
		if self.enabled and key and self.flow_model in (None, "", model.TITLE):
			self.flow_model = model.sarvam_flow_model(key)
		if self.flow_model and not (model.has_flow() and frappe.db.exists("Flow Model", self.flow_model)):
			frappe.throw(_("Flow Model {0} does not exist.").format(self.flow_model))
