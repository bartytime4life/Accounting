"""tests/fixtures/shipping and tests/fixtures/desk were written by those apps themselves, so these tests fail if they stop agreeing."""
import hashlib
import json
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from src import app, outbox, publishing, shipping, starters
from tests.test_online import OnlineTest

FIXTURES = Path(__file__).parent / "fixtures"

RULES = Path(__file__).parent.parent / "docs" / "alignment"


def record(module, kind, key, /, **fields):
    return dict(spec="0.2.3", site="prairie-test", module=module, type=kind, id=key, rev=1, at="2026-01-05T00:00:00Z", by="u-1",
                record=dict(fields, id=key, updated_at="2026-01-05T00:00:00Z", updated_by="u-1"))


def back(key, qty, **change):
    line = dict(line=1, po_line=1, demand_signal="DS-0001", item="BIKE", description="City bike", qty=qty, damaged_qty=0, lot=None, serials=[])
    return record("shipping", "arrival", key, **dict(dict(status="recorded", kind="customer_return", purchase_order=None, shipment="SH-0001",
                                                        arrived_date="2026-01-06", carrier=None, tracking=None, lines=[line]), **change))


def publish(root, module, kind, *records, more=False):
    """Replaces what the app shared before, or adds another kind of record to it."""
    if not records:
        return
    folder = root / module
    folder.mkdir(parents=True, exist_ok=True)
    content = "".join(json.dumps(r) + "\n" for r in records).encode()
    name = f"{module}.{kind}.000001.jsonl"
    (folder / name).write_bytes(content)
    before = json.loads((folder / "manifest.json").read_text())["files"] if more else []
    (folder / "manifest.json").write_text(json.dumps(dict(spec="0.2.3", site="prairie-test", module=module, files=before + [
        dict(name=name, bytes=len(content), sha256=hashlib.sha256(content).hexdigest(), records=len(records))])))


def sale(key="DS-0001", **change):
    return record("desk", "demand_signal", key, **dict(dict(status="confirmed", kind="sale", item="BIKE", qty=10, due_date="2026-02-01",
                                                          price=45000, currency="USD", order_reference="Their PO 7"), **change))


def shipment(key="SH-0001", qty=4, **change):
    line = dict(line=1, demand_signal="DS-0001", item="BIKE", description="City bike", qty=qty, stock_module="desk")
    return record("shipping", "shipment", key, **dict(dict(status="shipped", kind="sale", customer="CUS-0001", vendor=None, ship_to="1 Road",
                                                         shipped_date="2026-01-05", carrier="UPS", tracking="1Z", lines=[line]), **change))


def invoice(quantity=4, line=1, **change):
    return dict(dict(kind="invoice", shipment="SH-0001", number="1", party="Bike Shop", date="2026-01-05", due="2026-02-05", request_id="i1",
                     items=[dict(line=line, description="City bike", code="4000", quantity=str(quantity), price="450")]), **change)


def return_credit(quantity=1, amount="450", **change):
    return dict(dict(document=1, date="2026-01-06", request_id="credit", items=[dict(item=0, amount=amount)],
                     returned=[dict(item=0, quantity=quantity)]), **change)


class Files(unittest.TestCase):
    def test_reads_what_the_other_apps_wrote(self):
        found = {name: outbox.Outbox(FIXTURES / name, "prairie-test", name).read() for name in ("shipping", "desk")}
        self.assertEqual([f["problems"] for f in found.values()], [[], []])
        sent = found["shipping"]["records"]["shipment"]
        self.assertEqual({key: (r["status"], r["lines"][0]["qty"]) for key, r in sent.items()}, {"SH-0001": ("shipped", 4), "SH-0002": ("cancelled", 6)})
        sale = found["desk"]["records"]["demand_signal"][sent["SH-0001"]["lines"][0]["demand_signal"]]
        self.assertEqual((sale["price"], sale["currency"], sale["order_reference"]), (45000, "USD", "PO 7781"))


    def test_reads_returns(self):
        found = outbox.Outbox(FIXTURES / "returns", "prairie-test", "shipping").read()
        self.assertEqual(found["problems"], [])
        self.assertEqual({k: r["kind"] for k, r in found["records"]["shipment"].items()},
                         {"SH-0001": "vendor_return", "SH-0002": "sale", "SH-0003": "vendor_return"})
        self.assertEqual(shipping.returned(found), ({("SH-0002", 1): 1}, {"SH-0002": ["AV-0002"]}, {}))


class Shipping(OnlineTest):
    def setUp(self):
        super().setUp()
        self.out = self.root / "outbox"
        self.link(self.site)
        self.post("/contacts", kind="customer", name="Bike Shop", address="1 Road", terms=30)
        publish(self.out, "desk", "demand_signal", sale())
        publish(self.out, "shipping", "shipment", shipment())

    def send_shipping(self, *records):
        publish(self.out, "shipping", "shipment", *(r for r in records if r["type"] == "shipment"))
        publish(self.out, "shipping", "arrival", *(r for r in records if r["type"] == "arrival"), more=True)

    def link(self, site):
        box = outbox.Outbox(self.out / "purchasing", "prairie-test")
        site.__init__(self.store, shared=box)

    def post(self, path, status=(200, 201), browser=None, **data):
        reply = (browser or self.owner).post(self.base + path, **data)
        self.assertIn(reply[0], status if isinstance(status, tuple) else (status,), reply[1])
        return reply[1]

    def connect(self, on=True):
        return self.post("/shipping/connect", on=on)

    def shipments(self):
        status, found = self.owner.get(self.base + "/shipping")
        self.assertEqual((status, found["problems"]), (200, []))
        return found["shipments"]

    def shared(self):
        """The newest version of each customer, read as the other apps would."""
        manifest, newest = json.loads((self.out / "ledger" / "manifest.json").read_text()), {}
        for n, listed in enumerate(manifest["files"], 1):
            content = (self.out / "ledger" / listed["name"]).read_bytes()
            self.assertEqual((listed["name"], listed["bytes"], listed["sha256"], listed["records"]),
                             (f"ledger.customer.{n:06d}.jsonl", len(content), hashlib.sha256(content).hexdigest(), content.count(b"\n")))
            for line in map(json.loads, content.decode().splitlines()):
                self.assertEqual(line["rev"], newest.get(line["id"], dict(rev=0))["rev"] + 1)
                newest[line["id"]] = line
        return newest

    def test_an_owner_turns_sharing_on(self):
        self.assertEqual(self.owner.get(self.base + "/shipping")[0], 404)
        self.assertFalse((self.out / "ledger").exists())
        self.post("/documents", 400, **invoice())
        self.post("/shipping/connect", 403, self.member("books@example.com", "bookkeeper"), on=True)
        self.connect()
        self.assertIn(b' data-shipments="on">', self.owner.get(self.base + "/")[1])
        self.assertEqual(self.owner.get(self.base + "/settings/data")[1]["shipping"], dict(connected=True, available=False, site="prairie-test", error=None))
        self.connect(False)
        self.post("/contacts", kind="customer", name="Private")
        self.assertEqual(list(self.shared()), ["CUS-0001"])
        self.assertNotIn(b"data-shipments", self.owner.get(self.base + "/")[1])

    def settled(self):
        self.site.share_customers()
        return json.loads((self.out / "ledger" / "books.json").read_text()).get("shipments", {}).get("settled")

    def test_operations_learns_which_shipments_still_need_an_invoice(self):
        self.connect()
        self.assertEqual(self.settled(), {"SH-0001": False})
        self.post("/documents", **invoice(3))
        self.assertEqual(self.settled(), {"SH-0001": False})
        self.post("/documents", **invoice(1, number="1002", request_id="i2"))
        self.assertEqual(self.settled(), {"SH-0001": True})
        text = (self.out / "ledger" / "books.json").read_text()
        for private in ("Bike", "1002", "450", "CUS-"):
            self.assertNotIn(private, text)
        path = next((self.out / "shipping").glob("shipping.shipment.*.jsonl"))
        content = path.read_bytes()
        path.write_bytes(content + b" ")
        self.assertIsNone(self.settled())  # Unknown, and not uninvoiced.
        path.write_bytes(content)
        self.assertEqual(self.settled(), {"SH-0001": True})
        self.connect(False)
        self.assertNotIn("shipments", json.loads((self.out / "ledger" / "books.json").read_text()))

    def test_customers_are_published_as_the_rules_say(self):
        self.post("/contacts", kind="vendor", name="A vendor")
        self.connect()
        first = self.shared()
        line = first["CUS-0001"]
        fields = json.loads((RULES / "records.json").read_text())["records"]["customer"]
        self.assertLessEqual(set(fields), set(line["record"]))
        self.assertEqual((list(first), line["spec"], line["site"], line["by"][:2]), (["CUS-0001"], publishing.SPEC, "prairie-test", "u-"))
        self.assertEqual({k: line["record"][k] for k in ("name", "address", "terms_days", "status")},
                         dict(name="Bike Shop", address="1 Road", terms_days=30, status="active"))
        self.shipments()
        self.assertEqual(self.shared(), first)  # Nothing changed, so nothing new is written.
        self.post("/contacts", kind="customer", id=1, name="Bikes & Co", terms=None, active=False)
        self.post("/documents", kind="invoice", number="9", party="New one", date="2026-01-05", due="2026-01-05", request_id="n",
                  items=[dict(description="x", code="4000", quantity="1", price="1")])
        now = self.shared()
        self.assertEqual([(r["rev"], r["record"]["name"], r["record"]["status"]) for r in now.values()],
                         [(2, "Bikes & Co", "inactive"), (1, "New one", "active")])

    def test_the_version_matches_the_shared_rules(self):
        self.assertEqual(json.loads((RULES / "CHECKSUMS.json").read_text())["version"], publishing.SPEC)
        records = json.loads((RULES / "records.json").read_text())
        self.assertEqual(list(outbox.SHIPPED), records["records"]["shipment_line"])

    def test_a_restore_never_reuses_a_number(self):
        self.connect()
        backup = self.post("/backups/create")
        self.post("/contacts", kind="customer", name="Later")
        self.assertEqual(self.shared()["CUS-0002"]["record"]["name"], "Later")
        name = self.owner.get(self.base + "/settings/data")[1]["backups"][0]["name"]
        self.assertTrue(backup)
        self.post("/backups/restore", name=name)
        self.assertEqual(self.shared()["CUS-0002"]["record"]["status"], "inactive")
        self.post("/contacts", kind="customer", name="Someone else")
        self.post("/contacts", kind="customer", name="Later")
        shared = self.shared()
        self.assertEqual({k: (r["record"]["name"], r["record"]["status"]) for k, r in shared.items()},
                         {"CUS-0001": ("Bike Shop", "active"), "CUS-0002": ("Later", "active"), "CUS-0003": ("Someone else", "active")})

    def test_a_problem_in_the_folder_never_blocks_bookkeeping(self):
        self.connect()
        first = self.out / "ledger" / "ledger.customer.000001.jsonl"
        original = first.read_bytes()
        first.write_text("something else\n")
        self.post("/contacts", kind="customer", name="Second")
        self.assertIn("was changed after it was shared", self.owner.get(self.base + "/settings/data")[1]["shipping"]["error"])
        self.assertIn("was changed after it was shared", self.owner.get(self.base + "/shipping")[1]["problems"][0])
        first.write_bytes(original)
        self.shipments()
        self.assertEqual(len(self.shared()), 2)
        with mock.patch.object(publishing.os, "replace", side_effect=OSError("disk full")):
            self.post("/contacts", kind="customer", name="Third")
        self.shipments()
        self.assertEqual(self.shared()["CUS-0003"]["rev"], 1)

    def test_an_invoice_follows_its_shipment(self):
        self.connect()
        found, = self.shipments()
        self.assertEqual((found["party"], found["contact"], found["terms"], found["reference"]), ("Bike Shop", 1, 30, "Their PO 7"))
        self.assertEqual(found["lines"], [dict(line=1, item="BIKE", sale="DS-0001", sent=4, invoiced=0, returned=0, credited=0, price="45000", description="City bike")])
        self.post("/documents", **invoice(3))
        self.assertEqual(self.shipments()[0]["lines"][0]["invoiced"], 3)
        self.assertIn("invoice 5 of “City bike”, but only 4 were shipped", self.post("/documents", 400, **invoice(2, number="2", request_id="i2")))
        self.post("/documents", **invoice(1, number="2", request_id="i2"))
        self.post("/void", document=1, date="2026-01-06", request_id="v")
        self.assertEqual(self.shipments()[0]["lines"][0]["invoiced"], 1)
        publish(self.out, "shipping", "shipment", shipment(status="cancelled"))
        self.assertTrue(self.shipments()[0]["cancelled"])
        self.assertIn("can't be invoiced", self.post("/documents", 400, **invoice(1, number="3", request_id="i3")))
        self.post("/void", document=2, date="2026-01-06", request_id="v2")
        self.assertEqual(self.shipments(), [])

    def test_refuses_what_does_not_match_the_shipment(self):
        self.connect()
        self.post("/contacts", kind="customer", name="Other")
        for message, change in (("went to Bike Shop", dict(party="Other")), ("can't be invoiced", dict(shipment="SH-0099")), ("can't be invoiced", dict(shipment=[])),
                                ("once", dict(line=2)), ("once", dict(line=True)), ("at least one line", dict(line=None)),
                                ("whole quantities", dict(quantity="1.5"))):
            self.assertIn(message, self.post("/documents", 400, **invoice(**dict(dict(quantity=1), **change))))
        bill = invoice(1, kind="bill")
        bill["items"][0]["code"] = "5000"
        self.assertIn("Only an invoice", self.post("/documents", 400, **bill))
        self.assertEqual(self.shipments()[0]["lines"][0]["invoiced"], 0)

    def test_returned_units_are_credited_once(self):
        self.connect()
        self.send_shipping(shipment())
        self.post("/documents", **invoice(4))
        self.send_shipping(shipment(), back("AV-0001", 3), back("AV-0002", 1, status="cancelled"), back("AV-0003", 9, kind="purchase", shipment=None))
        found, = self.shipments()
        self.assertEqual((found["to_invoice"], found["to_credit"], found["returns"], found["lines"][0]["returned"]), (0, 3, ["AV-0001"], 3))

        def give(status, quantity, amount="450", item=0, returned=None):
            return self.post("/credits", status, document=1, date="2026-01-06", items=[dict(item=0, amount=amount)], request_id=f"c{next(ids)}",
                             returned=[dict(item=item, quantity=quantity)] if returned is None else returned)
        ids = iter(range(99))
        for wrong in (5, 0, True, "1"):
            self.assertIn("more than is left", give(400, wrong))
        self.assertIn("shipped items", give(400, 1, item=1))
        self.assertIn("once", give(400, 1, returned=[dict(item=0, quantity=1)] * 2))
        self.assertIn("Choose what was returned", give(400, 1, returned=[]))
        give(201, 1)
        self.assertEqual(self.shipments()[0]["to_credit"], 2)
        give(201, 2, "900")
        found, = self.shipments()
        self.assertEqual((found["to_invoice"], found["to_credit"], found["lines"][0]["credited"]), (0, 0, 3))
        self.assertIn("more than is left", give(400, 2, "10"))
        books = self.owner.get(self.base + "/books")[1]
        self.assertEqual([(r["item"], r["quantity"]) for r in books["return_credits"]], [(0, 1), (0, 2)])

    def test_units_returned_before_the_invoice_need_neither(self):
        self.connect()
        self.send_shipping(shipment(), back("AV-0001", 1))
        self.assertEqual((self.shipments()[0]["to_invoice"], self.shipments()[0]["to_credit"]), (3, 0))
        before = self.owner.get(self.base + "/books")
        self.assertIn("return", self.post("/documents", 400, **invoice(4)))
        self.assertEqual(self.owner.get(self.base + "/books"), before)
        self.post("/documents", **invoice(3))
        self.assertEqual((self.shipments()[0]["to_invoice"], self.shipments()[0]["to_credit"]), (0, 0))

    def test_return_credit_rechecks_units_and_rolls_back_the_refund(self):
        self.connect()
        self.post("/documents", **invoice())
        self.post("/payments", document=1, amount="1800", date="2026-01-05", code="1000", request_id="paid")
        self.send_shipping(shipment(), back("AV-0001", 1))
        before = self.owner.get(self.base + "/books")
        self.post("/credits", 400, **return_credit(2, "900", code="1000"))
        self.post("/credits", 400, **return_credit(1, "1800", code="1000"))
        self.assertEqual(self.owner.get(self.base + "/books"), before)
        self.post("/credits", **return_credit(code="1000"))
        posted = self.owner.get(self.base + "/books")
        self.assertEqual(posted[1]["documents"][0]["credits"][0]["refund"], "45000")
        self.post("/credits", 400, **return_credit(request_id="second-tab", code="1000"))
        self.assertEqual(self.owner.get(self.base + "/books"), posted)

    def test_cancellation_reopens_only_the_credited_units(self):
        self.connect()
        self.post("/documents", **invoice())
        self.send_shipping(shipment(), back("AV-0001", 2))
        self.post("/credits", **return_credit())
        self.send_shipping(shipment(), back("AV-0001", 2, status="cancelled"))
        self.assertEqual(self.shipments()[0]["to_invoice"], 1)
        self.post("/credits", 400, **return_credit(request_id="stale"))
        self.post("/documents", 400, **invoice(2, request_id="i2", number="2"))
        self.post("/documents", **invoice(1, request_id="i2", number="2"))
        self.assertEqual((self.shipments()[0]["to_invoice"], self.shipments()[0]["to_credit"]), (0, 0))

    def test_split_invoices_share_the_same_return_balance(self):
        self.connect()
        self.post("/documents", **invoice(2))
        self.post("/documents", **invoice(2, request_id="i2", number="2"))
        self.send_shipping(shipment(), back("AV-0001", 1))
        self.post("/credits", **return_credit(document=2))
        self.post("/credits", 400, **return_credit(request_id="first-invoice"))
        self.assertEqual(self.shipments()[0]["to_invoice"], 0)

    def test_conflicting_returns_hold_only_the_affected_shipment(self):
        self.connect()
        self.post("/documents", **invoice(2))
        for change in (dict(item="HELMET"), dict(po_line=9), dict(demand_signal="DS-0009"), dict(qty=4)):
            with self.subTest(change=change):
                wrong = back("AV-0002", 2)
                wrong["record"]["lines"][0].update(change)
                self.send_shipping(shipment(), shipment("SH-0002"), back("AV-0001", 1), wrong)
                held, other = self.shipments()
                self.assertIn("AV-0002", held["problem"])
                self.assertFalse(other.get("problem"))
                self.post("/credits", 400, **return_credit())
                self.post("/documents", 400, **invoice(1, request_id="i2", number="2"))
                self.post("/shipments/close", 400, shipment="SH-0001", reason="Warranty")
        self.post("/documents", **invoice(4, shipment="SH-0002", request_id="i2", number="2"))
        # Older feeds can omit the optional demand signal. A damaged unit still came back.
        corrected = back("AV-0002", 2)
        line = corrected["record"]["lines"][0]
        line.pop("demand_signal")
        line["damaged_qty"] = 1
        self.send_shipping(shipment(), shipment("SH-0002"), back("AV-0001", 1), corrected)
        self.post("/credits", **return_credit())
        self.assertEqual(self.shipments()[0]["to_credit"], 0)

    def test_disconnected_or_incomplete_shipping_cannot_confirm_a_return(self):
        self.connect()
        self.post("/documents", **invoice())
        self.send_shipping(shipment(), back("AV-0001", 1))
        self.assertEqual(self.shipments()[0]["to_credit"], 1)
        (self.out / "shipping" / "shipping.arrival.000001.jsonl").unlink()
        self.post("/credits", 400, **return_credit())
        self.post("/void", document=1, date="2026-01-06", request_id="void")
        self.post("/documents", 400, **invoice(4, request_id="i2", number="2"))
        self.send_shipping(shipment(), back("AV-0001", 1, status="cancelled"))
        self.post("/documents", **invoice(4, request_id="i2", number="2"))
        self.send_shipping(shipment(), back("AV-0001", 1))
        self.connect(False)
        self.post("/credits", 400, **return_credit(document=3))
        # Monetary credits don't depend on a shipment.
        self.post("/credits", **return_credit(document=3, returned=None))

    def test_a_mixed_shipment_cannot_silently_close_both_balances(self):
        self.connect()
        first = shipment()["record"]["lines"][0]
        sent = shipment(lines=[first, dict(first, line=2, item="HELMET", qty=3, demand_signal=None)])
        self.send_shipping(sent)
        self.post("/documents", **invoice())
        self.send_shipping(sent, back("AV-0001", 1))
        found, = self.shipments()
        self.assertEqual((found["to_invoice"], found["to_credit"]), (3, 1))
        close = dict(shipment=found["id"], reason="Warranty")
        self.post("/shipments/close", 400, **close)
        self.post("/shipments/close", 400, **close, to_invoice=3, to_credit=0)
        self.assertIsNone(self.shipments()[0]["closed"])
        self.post("/shipments/close", **close, to_invoice=3, to_credit=1)
        self.assertEqual(self.shipments()[0]["closed"], "Warranty")
        self.send_shipping(sent, back("AV-0001", 2))
        self.post("/shipments/close", 400, **close, to_invoice=3, to_credit=1)
        self.assertIsNone(self.shipments()[0]["closed"])

    def test_an_old_shipment_without_an_invoice_is_pointed_out(self):
        # Check R17 of the shared rules.
        rules = json.loads((RULES / "reconciliation.json").read_text())
        self.assertEqual(rules["defaults"]["shipment_without_invoice_days"], shipping.INVOICE_DAYS)
        self.connect()
        ago = lambda days: (date.today() - timedelta(days)).isoformat()
        self.send_shipping(shipment(shipped_date=ago(5)), shipment("SH-0002", shipped_date=ago(6)))
        self.assertEqual({s["id"]: s["late"] for s in self.shipments()}, {"SH-0001": None, "SH-0002": 6})
        close = dict(shipment="SH-0002", reason="Sample")
        self.assertIn("reason", self.post("/shipments/close", 400, **dict(close, reason=" ")))
        self.assertIn("Nothing is left", self.post("/shipments/close", 400, **dict(close, shipment="SH-0009")))
        self.post("/shipments/close", **close)
        self.assertEqual({s["id"]: (s["late"], s["closed"]) for s in self.shipments()}, {"SH-0001": (None, None), "SH-0002": (None, "Sample")})
        self.assertIn("Nothing is left", self.post("/shipments/close", 400, **close))
        # One unit came back, so the numbers changed and someone should look again.
        self.send_shipping(shipment("SH-0002", shipped_date=ago(6)), back("AV-0001", 1, shipment="SH-0002"))
        self.assertEqual((self.shipments()[0]["late"], self.shipments()[0]["closed"]), (6, None))

    def test_an_unrelated_sale_cannot_supply_a_price_or_order_number(self):
        self.connect()
        line = shipment()["record"]["lines"][0]
        for change, fields, reason in (
            (dict(kind="forecast"), {}, "sale"),
            (dict(status="draft"), {}, "draft"),
            (dict(status="cancelled"), {}, "cancelled"),
            (dict(item="WHEEL"), {}, "item"),
            (dict(customer="CUS-0002"), {}, "customer"),
            ({}, dict(stock_module="purchasing"), "stock"),
            ({}, dict(demand_signal="DS-0099"), "find"),
        ):
            with self.subTest(change=change, fields=fields):
                publish(self.out, "desk", "demand_signal", sale(**change))
                publish(self.out, "shipping", "shipment", shipment(lines=[dict(line, **fields)]))
                found, = self.shipments()
                item, = found["lines"]
                self.assertEqual((found["reference"], item["price"], item["sent"]), (None, None, 4))
                self.assertIn(reason, item["warning"])
        # A person can still check the agreed price and enter it by hand.
        self.post("/documents", **invoice(2))
        self.assertEqual(self.shipments()[0]["lines"][0]["invoiced"], 2)

    def test_checks_each_sale_separately_and_keeps_fulfilled_prices(self):
        self.connect()
        line = shipment()["record"]["lines"][0]
        publish(self.out, "shipping", "shipment", shipment(lines=[line, dict(line, line=2, demand_signal="DS-0002")]))
        good = sale("DS-0002", status="fulfilled", customer="CUS-0001", price=50000, order_reference="PO 8")
        publish(self.out, "desk", "demand_signal", sale(customer="CUS-0002"), good)
        found, = self.shipments()
        self.assertEqual(found["reference"], "PO 8")
        self.assertEqual([l["price"] for l in found["lines"]], [None, "50000"])
        self.assertNotIn("warning", found["lines"][1])
        # Two different orders cannot be represented by a single order number.
        publish(self.out, "desk", "demand_signal", sale(customer=None), good)
        found, = self.shipments()
        self.assertIsNone(found["reference"])
        self.assertEqual([l["price"] for l in found["lines"]], ["45000", "50000"])

    def test_what_waits_or_goes_to_vendors_is_left_out(self):
        self.connect()
        publish(self.out, "shipping", "shipment", shipment(status="packed", shipped_date=None),
                shipment("SH-0002", kind="vendor_return", customer=None, vendor="VEN-0001"),
                shipment("SH-0003", customer=None, lines=[dict(shipment()["record"]["lines"][0], demand_signal="DS-0009", description=None)]))
        found, = self.shipments()
        self.assertEqual((found["id"], found["party"], found["lines"][0]["price"], found["lines"][0]["description"]), ("SH-0003", None, None, "BIKE"))

    def test_older_books_are_upgraded(self):
        db = app.connect(":memory:")
        self.addCleanup(db.close)
        app.initialize(db, *starters.build("sole", "both"))
        db.executescript("DROP TABLE invoice_shipments; DROP TABLE return_credits; DROP TABLE closed_shipments; DROP INDEX contacts_customer; ALTER TABLE contacts DROP COLUMN customer")
        app.initialize(db)
        app.initialize(db)
        self.assertEqual(shipping.rows(db), [])


if __name__ == "__main__":
    unittest.main()
