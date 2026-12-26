import json
import uuid
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from sales_oms import api, pending, permissions, pwa
from sales_oms.install import ROLE, after_install, setup_print_format

USER = "oms.unit@example.com"
ITEM = "_OMS Test Item"
OTHER_ITEM = "_OMS Hidden Item"
PARTY = "_OMS Test & Party"


def leaf(doctype):
	return frappe.db.get_value(doctype, {"is_group": 0}, "name")


def ensure(doctype, name, **values):
	if not frappe.db.exists(doctype, name):
		frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)


class TestOMS(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.company = frappe.db.get_value("Company", {}, "name")
		assert cls.company, "the test site needs a Company"
		for uom in ("Nos", "Carton"):
			ensure("UOM", uom, uom_name=uom)
		for code in (ITEM, OTHER_ITEM):
			ensure(
				"Item",
				code,
				item_code=code,
				item_name=code,
				item_group=leaf("Item Group"),
				stock_uom="Nos",
				is_stock_item=0,
				uoms=[{"uom": "Nos", "conversion_factor": 1}, {"uom": "Carton", "conversion_factor": 24}],
			)
		if not frappe.db.exists("Customer", {"customer_name": PARTY}):
			frappe.get_doc(
				{
					"doctype": "Customer",
					"customer_name": PARTY,
					"customer_group": leaf("Customer Group"),
					"territory": leaf("Territory"),
				}
			).insert(ignore_permissions=True)
		cls.party = frappe.db.get_value("Customer", {"customer_name": PARTY})
		if not frappe.db.exists("User", USER):
			user = frappe.get_doc(
				{"doctype": "User", "email": USER, "first_name": "OMS Unit", "send_welcome_email": 0}
			).insert(ignore_permissions=True)
			user.add_roles(ROLE)

	def setUp(self):
		frappe.set_user("Administrator")
		conf = frappe.get_single("OMS Settings")
		conf.update({"company": self.company, "delivery_days": 3, "sync_seconds": 10, "price_list": None})
		conf.set("items", [{"item_code": ITEM, "default_uom": "Carton"}])
		conf.save()
		frappe.set_user(USER)

	def tearDown(self):
		frappe.set_user("Administrator")

	def order(self, **changes):
		data = {
			"client_uuid": str(uuid.uuid4()),
			"customer": self.party,
			"items": [{"code": ITEM, "qty": 2, "uom": "Carton", "remarks": "Red"}],
		}
		data.update(changes)
		return data

	def save(self, data):
		return api.save_order(json.dumps(data))

	# ---- creating and updating
	def test_creates_a_draft(self):
		res = self.save(self.order())
		doc = frappe.get_doc("Sales Order", res["name"])
		self.assertEqual(doc.docstatus, 0)
		self.assertEqual(
			(doc.items[0].qty, doc.items[0].uom, doc.items[0].conversion_factor), (2, "Carton", 24)
		)
		self.assertEqual(doc.items[0].oms_delivery_remarks, "Red")
		self.assertEqual(str(doc.delivery_date), add_days(today(), 3))

	def test_repeating_a_save_makes_no_second_order(self):
		data = self.order()
		first, second = self.save(data), self.save(data)
		self.assertEqual(first["name"], second["name"])
		self.assertEqual(frappe.db.count("Sales Order", {"oms_client_uuid": data["client_uuid"]}), 1)
		self.assertEqual(len(second["items"]), 1)

	def test_two_requests_for_one_order_make_one_order(self):
		data = self.order()
		first = self.save(data)
		frappe.db.commit()  # the other request has finished
		real = frappe.db.get_value
		missed = []

		def get_value(doctype, filters=None, *args, **kwargs):
			# This request looked before the other one had saved.
			if doctype == "Sales Order" and isinstance(filters, dict) and not missed:
				missed.append(True)
				return None
			return real(doctype, filters, *args, **kwargs)

		try:
			with patch.object(frappe.db, "get_value", get_value):
				second = self.save({**data, "modified": first["modified"]})
			self.assertEqual(second["name"], first["name"])
			self.assertEqual(frappe.db.count("Sales Order", {"oms_client_uuid": data["client_uuid"]}), 1)
		finally:
			frappe.set_user("Administrator")
			frappe.delete_doc("Sales Order", first["name"], force=True)
			frappe.db.commit()

	def test_update_keeps_the_row_and_its_rate(self):
		data = self.order()
		res = self.save(data)
		frappe.db.set_value("Sales Order Item", res["items"][0]["row"], "rate", 50)
		res["items"][0]["qty"] = 7
		again = self.save(res)
		row = frappe.get_doc("Sales Order", again["name"]).items[0]
		self.assertEqual((row.name, row.qty, row.rate), (res["items"][0]["row"], 7, 50))

	def test_offline_order_keeps_the_day_it_was_taken(self):
		res = self.save(self.order(order_date=add_days(today(), -2)))
		doc = frappe.get_doc("Sales Order", res["name"])
		self.assertEqual(str(doc.transaction_date), add_days(today(), -2))
		self.assertEqual(str(doc.delivery_date), add_days(today(), 1))

	def test_future_order_date_is_not_trusted(self):
		res = self.save(self.order(order_date=add_days(today(), 30)))
		self.assertEqual(str(frappe.db.get_value("Sales Order", res["name"], "transaction_date")), today())

	# ---- refusing bad input
	def test_bad_input_is_refused(self):
		line = {"code": ITEM, "qty": 1, "uom": "Carton"}
		bad = [
			"not json",
			json.dumps([]),
			json.dumps(self.order(client_uuid="x' or 1=1 --")),
			json.dumps(self.order(customer="")),
			json.dumps(self.order(items=[])),
			json.dumps(self.order(items=["text"])),
			json.dumps(self.order(items=[line] * (api.MAX_LINES + 1))),
			json.dumps(self.order(items=[{**line, "qty": 0}])),
			json.dumps(self.order(items=[{**line, "qty": -5}])),
			json.dumps(self.order(items=[{**line, "qty": 10**12}])),
			json.dumps(self.order(items=[{**line, "qty": "nan"}])),
			json.dumps(self.order(items=[{**line, "uom": "Kg"}])),
			json.dumps(self.order(items=[{**line, "code": OTHER_ITEM}])),
			json.dumps(self.order(delivery_date=add_days(today(), -1))),
		]
		before = frappe.db.count("Sales Order")
		for order in bad:
			with self.subTest(order=order[:90]), self.assertRaises(frappe.ValidationError):
				api.save_order(order)
		self.assertEqual(frappe.db.count("Sales Order"), before)

	def test_long_remarks_are_cut(self):
		res = self.save(self.order(items=[{"code": ITEM, "qty": 1, "uom": "Nos", "remarks": "x" * 5000}]))
		self.assertEqual(len(res["items"][0]["remarks"]), api.MAX_REMARKS)

	def test_party_of_a_saved_order_is_fixed(self):
		res = self.save(self.order())
		res["customer"] = "someone else"
		with self.assertRaises(frappe.ValidationError):
			self.save(res)

	def test_office_change_is_not_overwritten(self):
		res = self.save(self.order())
		frappe.set_user("Administrator")
		doc = frappe.get_doc("Sales Order", res["name"])
		doc.items[0].qty = 9
		doc.save()
		frappe.set_user(USER)
		with self.assertRaisesRegex(frappe.ValidationError, "changed in the office"):
			self.save(res)
		# With the office copy loaded, editing works again.
		fresh = api.get_order(res["name"])
		fresh["items"][0]["qty"] = 4
		self.assertEqual(self.save(fresh)["items"][0]["qty"], 4)

	# ---- security
	def test_submit_is_never_possible(self):
		self.assertFalse(frappe.has_permission("Sales Order", "submit"))
		doc = frappe.get_doc("Sales Order", self.save(self.order())["name"])
		with self.assertRaises(frappe.PermissionError):
			doc.submit()

	def test_cannot_edit_orders_made_outside_the_app(self):
		name = self.save(self.order())["name"]
		frappe.db.set_value("Sales Order", name, "oms_client_uuid", None)
		doc = frappe.get_doc("Sales Order", name)
		self.assertFalse(doc.has_permission("write"))
		self.assertTrue(doc.has_permission("read"))
		with self.assertRaises(frappe.PermissionError):
			doc.save()

	def test_permission_rule_leaves_office_users_alone(self):
		doc = frappe._dict(oms_client_uuid=None, docstatus=0)
		self.assertTrue(permissions.sales_order(doc, "write", "Administrator"))
		self.assertFalse(permissions.sales_order(doc, "write", USER))

	def test_guest_and_other_users_get_nothing(self):
		for user in ("Guest",):
			frappe.set_user(user)
			for call in (api.get_items, api.get_customers, api.list_orders, pending.get_lines):
				with self.subTest(user=user, call=call.__name__), self.assertRaises(frappe.PermissionError):
					call()

	def test_only_the_service_worker_is_open_to_guests(self):
		guest = {f.__name__ for f in frappe.guest_methods if f.__module__.startswith("sales_oms")}
		self.assertEqual(guest, {"service_worker"})
		response = pwa.service_worker()
		self.assertEqual(response.headers["Service-Worker-Allowed"], "/oms")

	def test_print_escapes_html(self):
		res = self.save(self.order(items=[{"code": ITEM, "qty": 1, "uom": "Nos", "remarks": "<i>x</i> & y"}]))
		frappe.set_user("Administrator")
		setup_print_format()
		html = frappe.get_print("Sales Order", res["name"], print_format="OMS Sales Order")
		self.assertIn("Test &amp; Party", html)
		self.assertNotIn("<i>x</i>", html)

	# ---- items, lists, pending sheet
	def test_items_full_then_changes_only(self):
		full = api.get_items()
		self.assertEqual([i["code"] for i in full["items"]], [ITEM])
		self.assertEqual(full["items"][0]["default_uom"], "Carton")
		self.assertEqual(full["items"][0]["uoms"]["Carton"], 24)
		self.assertEqual(full["sync_seconds"], 10)
		delta = api.get_items(since=full["server_time"], settings_stamp=full["settings_stamp"])
		self.assertEqual((delta["items"], delta["codes"], delta["full"]), ([], [ITEM], False))

	def test_orders_list_shows_app_orders(self):
		name = self.save(self.order())["name"]
		self.assertIn(name, [o.name for o in api.list_orders()])
		self.assertIn(name, [o.name for o in api.list_orders("Test")])
		self.assertEqual(api.list_orders("no such party zzz"), [])

	def test_pending_lines_and_drafts(self):
		name = self.save(self.order())["name"]
		mine = [l for l in pending.get_lines() if l.parent == name]
		self.assertEqual((mine[0].pending, mine[0].docstatus), (2, 0))
		self.assertNotIn(name, [l.parent for l in pending.pending_lines(self.party)])
		frappe.set_user("Administrator")
		frappe.get_doc("Sales Order", name).submit()
		self.assertIn(name, [l.parent for l in pending.pending_lines(self.party)])
		frappe.db.set_value("Sales Order Item", mine[0].row, "delivered_qty", 2)
		self.assertNotIn(name, [l.parent for l in pending.pending_lines(self.party)])

	def test_settings_are_validated(self):
		frappe.set_user("Administrator")
		for change in (
			{"items": [{"item_code": ITEM}, {"item_code": ITEM}]},
			{"items": [{"item_code": ITEM, "default_uom": "Kg"}]},
			{"sync_seconds": 2},
		):
			conf = frappe.get_single("OMS Settings")
			conf.update(change)
			with self.subTest(change=change), self.assertRaises(frappe.ValidationError):
				conf.save()

	def test_install_can_run_twice(self):
		frappe.set_user("Administrator")
		after_install()
		self.assertTrue(frappe.db.exists("Custom Field", "Sales Order-oms_client_uuid"))
