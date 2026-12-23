"""tests/fixtures/purchasing was written by Purchasing Manager itself, so these tests fail if the two stop agreeing."""
import hashlib
import json
import os
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src import app, online, outbox, purchasing, starters
from tests.test_alignment import load
from tests.test_online import OnlineTest

FIXTURE = Path(__file__).parent / "fixtures" / "purchasing"
ORDERS = "purchasing.purchase_order."


class Files(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "purchasing"
        shutil.copytree(FIXTURE, self.folder, copy_function=shutil.copyfile)  # New files, whatever the age of the originals.
        self.box = outbox.Outbox(self.folder, "prairie-test")

    def orders(self):
        return self.box.read()["records"]["purchase_order"]

    def problem(self):
        problems = self.box.read()["problems"]
        self.assertEqual(len(problems), 1, problems)
        return problems[0]

    def manifest(self, change):
        path = self.folder / "manifest.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(json.dumps(data), encoding="utf-8")

    def rewrite(self, name, change):
        """Change a file and list it correctly, as if it had been published that way."""
        path = self.folder / name
        lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        change(lines[0])
        content = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines).encode()
        path.write_bytes(content)
        entry = dict(name=name, bytes=len(content), sha256=hashlib.sha256(content).hexdigest(), records=len(lines))
        self.manifest(lambda data: data.update(files=[entry if f["name"] == name else f for f in data["files"]]))

    def test_shared_rules_match_the_spec(self):
        records, statuses = load("records.json"), load("statuses.json")["records"]
        self.assertEqual(list(outbox.COMMON), records["common"])
        for kind, fields in outbox.FIELDS.items():
            self.assertEqual(list(fields), records["records"][kind])
            self.assertEqual(list(outbox.STATUSES[kind]), statuses[kind])
        self.assertEqual(list(outbox.LINE), records["records"]["purchase_order_line"])
        self.assertEqual("^" + outbox.IDS + "$", load("ids.json")["pattern"])
        self.assertLessEqual(set(purchasing.BILLABLE), set(statuses["purchase_order"]))

    def test_newest_version_of_each_record(self):
        found = self.box.read()
        self.assertEqual(found["problems"], [])
        self.assertEqual({key: o["status"] for key, o in found["records"]["purchase_order"].items()},
                         {"PO-1001": "partially_received", "PO-1003": "closed_short", "PO-1005": "issued", "PO-1006": "draft"})
        self.assertEqual(found["records"]["vendor"]["VEN-0001"]["terms_days"], 45)
        self.assertEqual(self.box.read(), found)

    def test_refuses_a_file_that_changed_and_what_follows_it(self):
        first = self.orders()
        name = max(p.name for p in self.folder.glob(ORDERS + "*"))
        path = self.folder / name
        content = path.read_bytes()
        path.write_bytes(content.replace(b'"draft"', b'"issue"'))
        self.assertIn(f"{name} was refused: its contents changed", self.problem())
        self.assertNotIn("PO-1006", self.orders())
        path.write_bytes(content)
        self.assertEqual(self.orders(), first)
        path.unlink()
        self.assertIn("it is missing", self.problem())
        (self.folder / (ORDERS + "000001.jsonl")).unlink()
        self.assertEqual(self.orders(), {})
        self.assertIn("VEN-0001", self.box.read()["records"]["vendor"])

    def test_refuses_a_gap(self):
        self.manifest(lambda data: data.update(files=[f for f in data["files"] if f["name"] != ORDERS + "000002.jsonl"]))
        self.assertIn("file 000002 is missing", self.problem())
        self.assertEqual({o["status"] for o in self.orders().values()}, {"draft"})

    def test_cached_batches_still_have_to_match_the_manifest(self):
        path = self.folder / "manifest.json"
        original = path.read_bytes()
        first = self.box.read()
        for field, value in (("bytes", 1), ("records", 2), ("records", True)):
            with self.subTest(field=field, value=value):
                data = json.loads(original)
                batch = next(f for f in data["files"] if f["name"] == ORDERS + "000001.jsonl")
                batch[field] = value
                path.write_text(json.dumps(data), encoding="utf-8")
                cached = self.box.read()
                self.assertEqual(cached, outbox.Outbox(self.folder, "prairie-test").read())
                self.assertIn("000001.jsonl was refused", self.problem())
                self.assertEqual(cached["records"]["purchase_order"], {})
                self.assertEqual(cached["records"]["vendor"], first["records"]["vendor"])
                path.write_bytes(original)
                self.assertEqual(self.box.read(), first)

    def test_refuses_an_untrustworthy_manifest(self):
        for change, message in ((dict(site="other"), "another site"), (dict(module="desk"), "another module"), (dict(spec="0.3.0"), "can't read"),
                                (dict(files=[dict(name="../../secret.jsonl", bytes=1, sha256="x", records=1)]), "not valid"), (dict(files={}), "not a list")):
            with self.subTest(message):
                before = (self.folder / "manifest.json").read_bytes()
                self.manifest(lambda data: data.update(change))
                self.assertIn(message, self.problem())
                self.assertEqual(self.orders(), {})
                (self.folder / "manifest.json").write_bytes(before)
        (self.folder / "manifest.json").write_text("[" * 100000)
        self.assertIn("could not be read", self.problem())
        shutil.rmtree(self.folder)
        self.assertIn("hasn't shared any files", self.problem())

    def test_refuses_records_it_could_misread(self):
        name = ORDERS + "000001.jsonl"
        original, listed = (self.folder / name).read_bytes(), (self.folder / "manifest.json").read_bytes()
        changes = {
            "not in USD": lambda r: r["record"]["lines"][0].update(currency="EUR"),
            "not a whole number": lambda r: r["record"]["lines"][0].update(qty=2.5),
            "missing a field": lambda r: r["record"]["lines"][0].pop("received_qty"),
            "field is missing": lambda r: r["record"].pop("approvers"),
            "same number": lambda r: r["record"]["lines"][1].update(line=1),
            "not one of the shared": lambda r: r["record"].update(status="Partial"),
            "vendor's number": lambda r: r["record"].update(vendor="Rim"),
            "somewhere else": lambda r: r.update(site="other"),
            "no valid number": lambda r: r.update(id="PO-1"),
        }
        for message, change in changes.items():
            with self.subTest(message):
                self.rewrite(name, change)
                self.assertIn(message, self.problem())
                self.assertEqual(self.orders(), {})
                (self.folder / name).write_bytes(original)
                (self.folder / "manifest.json").write_bytes(listed)

    def test_line_separators_inside_text_are_kept(self):
        self.rewrite("purchasing.vendor.000001.jsonl", lambda r: r["record"].update(name="Rim\u2028Co"))
        found = self.box.read()
        self.assertEqual((found["problems"], found["records"]["vendor"]["VEN-0001"]["name"]), ([], "Rim\u2028Co"))

    def test_mentions_an_unlisted_file_once_it_is_old(self):
        path = self.folder / (ORDERS + "999999.jsonl")
        path.write_text("{}\n")
        self.assertEqual(self.box.read()["problems"], [])
        os.utime(path, (1, 1))
        self.assertIn("doesn't list it", self.problem())


def bill(*lines, **change):
    items = [dict(line=n, description="Wheel", code="5000", quantity=str(q), price="25") for n, q in lines]
    return dict(dict(kind="bill", order="PO-1001", number="A1", party="Rim", date="2026-01-05", due="2026-02-05", request_id="b1", items=items), **change)


class Bills(unittest.TestCase):
    def setUp(self):
        self.db = app.connect(":memory:")
        self.addCleanup(self.db.close)
        app.initialize(self.db, *starters.build("sole", "both"))
        self.shared, self.seq = outbox.Outbox(FIXTURE, "prairie-test").read(), 0

    def send(self, *lines, status=201, shared=True, **change):
        self.seq += 1
        body = bill(*lines, **dict(dict(number=f"A{self.seq}", request_id=f"b{self.seq}"), **change))
        reply = app.act(self.db, "/documents", body, self.shared if shared else None)
        self.assertEqual(reply[1], status, reply[0])
        return reply[0]

    def refused(self, message, *lines, **change):
        before = list(self.db.iterdump())
        self.assertIn(message, self.send(*lines, status=400, **change))
        self.assertEqual(list(self.db.iterdump()), before)

    def order(self, key="PO-1001"):
        return next(o for o in purchasing.orders(self.db, self.shared)["orders"] if o["id"] == key)

    def test_orders_show_what_was_received_and_billed(self):
        self.assertEqual([o["id"] for o in purchasing.orders(self.db, self.shared)["orders"]], ["PO-1001", "PO-1003", "PO-1005"])
        self.assertEqual((self.order()["party"], self.order()["contact"], self.order()["terms"]), ("Example Rim Co.", None, 45))
        self.send((1, 30), (2, 10))
        self.send((1, 20))
        order = self.order()
        self.assertEqual([(l["limit"], l["received"], l["billed"], l["price"]) for l in order["lines"]], [(80, 50, 50, "2500"), (10, 10, 10, "150")])
        self.assertEqual(order["contact"], 1)
        self.assertEqual(app.snapshot(self.db)["bill_orders"][1], dict(document=1, item=1, purchase_order="PO-1001", line=2))

    def test_extra_items_do_not_shift_the_lines(self):
        body = bill((2, 4), (1, 5))
        body["items"].insert(0, dict(description="Shipping", code="5000", quantity="7", price="1"))
        self.send(items=body["items"])
        self.assertEqual([l["billed"] for l in self.order()["lines"]], [5, 4])

    def test_never_bills_more_than_was_ordered(self):
        self.send((1, 60))
        self.refused("bill 81 of “26 inch wheel”, but only 80 were ordered", (1, 21))
        self.send((1, 20))
        app.act(self.db, "/void", dict(document=1, date="2026-01-06", request_id="v"))
        self.assertEqual(self.order()["lines"][0]["billed"], 20)
        self.send((1, 60))
        self.refused("only 5 were received before the order was closed", (1, 6), order="PO-1003")
        self.send((1, 5), order="PO-1003")

    def test_vendor_is_matched_by_number(self):
        self.send((1, 1))
        app.act(self.db, "/contacts", dict(kind="vendor", id=1, name="Renamed Rims", terms=None))
        self.assertEqual(self.order()["contact"], 1)
        self.refused("from Renamed Rims. Use that vendor", (1, 1), party="Somebody Else")
        self.refused("not from Renamed Rims", (1, 1), party="Renamed Rims", order="PO-1005")
        self.send((1, 1), party="Renamed Rims")

    def test_refuses_what_is_not_on_the_order(self):
        self.refused("can't be billed", (1, 1), order="PO-1006")
        self.refused("can't be billed", (1, 1), order="PO-9999")
        self.refused("can't be billed", (1, 1), order=["PO-1001"])
        self.refused("can't be billed", (1, 1), shared=False)
        self.refused("once", (1, 1), (1, 1))
        for line in (3, 0, "1", True, 1.0):
            self.refused("once", (line, 1))
        self.refused("at least one line", (None, 1))
        self.refused("whole quantities", items=[dict(line=1, description="W", code="5000", quantity="1.5", price="1")])
        self.refused("Only a bill", items=[dict(line=1, description="W", code="4000", quantity="1", price="1")], kind="invoice")
        self.send((None, 1), order=None, shared=False)

    def pay(self, *documents, status=201, shared=True, **change):
        self.seq += 1
        body = dict(dict(applies=[dict(document=d, amount=a) for d, a in documents], code="1000", date="2026-01-07", request_id=f"p{self.seq}"), **change)
        before = list(self.db.iterdump())
        reply = app.act(self.db, "/payments", body, self.shared if shared else None)
        self.assertEqual(reply[1], status, reply[0])
        if status != 201:
            self.assertEqual(list(self.db.iterdump()), before)
        return reply[0]

    def memo(self):
        return self.db.execute("SELECT memo FROM journal ORDER BY id DESC LIMIT 1").fetchone()[0]

    def short(self):
        return {d: [w["short"] for w in items] for d, items in purchasing.waiting(self.db, self.shared).items()}

    def test_payment_waits_for_delivery(self):
        self.send((1, 40), (2, 10))
        self.send((1, 30))  # 50 of the 80 wheels arrived, and the first bill has 40 of them.
        self.send((None, 1), order=None)
        self.assertEqual(purchasing.orders(self.db, self.shared)["waiting"],
                         {2: [dict(order="PO-1001", description="Wheel", quantity=30, short=20, ended=False)]})
        self.assertIn("bill A2 is known to have arrived", self.pay((2, "1"), status=400))
        self.assertIn("bill A2 is", self.pay((1, "1"), (2, "1"), status=400))
        for early in (1, "true", None):
            self.pay((2, "1"), status=400, early=early)
        self.pay((1, "1"), (3, "1"))
        self.pay((1, "1"), early=True)
        self.assertNotIn("before delivery", self.memo())
        self.pay((2, "1"), early=True)
        self.assertEqual(self.memo(), "Payment · bill A2 · Rim · before delivery")
        self.pay((1, "1"), (2, "1"), early=True)
        self.assertEqual(self.memo(), "Payment · bills A1, A2 · Rim · before delivery")
        self.shared["records"]["purchase_order"]["PO-1001"]["lines"][0]["received_qty"] = 70
        self.assertEqual(self.short(), {})
        self.pay((2, "1"))

    def test_payment_does_not_wait_when_the_money_already_moved(self):
        self.send((1, 60))
        app.act(self.db, "/entries", dict(date="2026-01-07", description="Check", request_id="e", lines=[
            dict(code="2000", debit="10", credit=""), dict(code="1000", debit="", credit="10")]))
        entry = self.db.execute("SELECT max(id) FROM journal").fetchone()[0]
        self.pay((1, "10"), existing=entry)
        self.pay((1, "1"), shared=False)  # Not connected to Purchasing Manager.

    def test_voids_and_credits_stop_the_wait(self):
        self.send((1, 40))
        self.send((1, 40))
        self.assertEqual(self.short(), {2: [30]})
        credit = lambda amount: app.act(self.db, "/credits", dict(document=2, date="2026-01-06", request_id=amount, items=[dict(item=0, amount=amount)]))
        self.assertEqual(credit("740")[1], 201)
        self.assertEqual(self.short(), {2: [1]})  # Worth 10.4 wheels, and 10 are there.
        self.assertEqual(credit("10")[1], 201)
        self.assertEqual(self.short(), {})
        self.send((1, 40), order="PO-1005", status=400)
        app.act(self.db, "/void", dict(document=1, date="2026-01-06", request_id="v"))
        self.assertEqual(self.short(), {})

    def test_an_order_that_ended_or_cannot_be_read(self):
        self.send((1, 60))
        order = self.shared["records"]["purchase_order"]["PO-1001"]
        order["status"] = "closed_short"
        self.assertTrue(purchasing.waiting(self.db, self.shared)[1][0]["ended"])
        del self.shared["records"]["purchase_order"]["PO-1001"]
        self.assertEqual(self.short(), {1: [None]})
        self.pay((1, "1"), status=400)
        self.pay((1, "1"), early=True)

    def test_older_books_are_upgraded(self):
        self.send((None, 1), order=None)
        self.db.executescript("DROP TABLE bill_orders; DROP INDEX contacts_vendor; ALTER TABLE contacts DROP COLUMN vendor")
        app.initialize(self.db)
        app.initialize(self.db)
        self.send((1, 1))
        self.assertEqual(self.order()["contact"], 1)


class Online(OnlineTest):
    def setUp(self):
        super().setUp()
        folder = self.root / "outbox" / "purchasing"
        shutil.copytree(FIXTURE, folder)
        self.site = self.owner.site = online.Online(self.store, shared=outbox.Outbox(folder, "prairie-test"))

    def connect(self, on=True, browser=None):
        return (browser or self.owner).post(self.base + "/purchasing/connect", on=on)

    def test_an_owner_turns_it_on_and_off(self):
        self.assertEqual(self.owner.get(self.base + "/purchasing")[0], 404)
        self.assertEqual(self.owner.post(self.base + "/documents", **bill((1, 1)))[0], 400)
        reader, keeper = self.member("cpa@example.com", "accountant"), self.member("books@example.com", "bookkeeper")
        for browser in (reader, keeper):
            self.assertEqual(self.connect(browser=browser)[0], 403)
        self.assertEqual(self.connect()[0], 200)
        self.assertIn(b'data-orders="on"', self.owner.get(self.base + "/")[1])
        self.assertEqual(len(reader.get(self.base + "/purchasing")[1]["orders"]), 3)
        self.assertEqual(reader.post(self.base + "/documents", **bill((1, 1)))[0], 403)
        self.assertEqual(keeper.post(self.base + "/documents", **bill((1, 1))), (201, True))
        pay = dict(applies=[dict(document=1, amount="1")], code="1000", date="2026-01-07", request_id="p1")
        self.assertEqual(keeper.post(self.base + "/payments", **pay), (201, True))
        self.assertEqual(keeper.post(self.base + "/documents", **bill((1, 60), number="A2", request_id="b2"))[0], 201)
        self.assertEqual(list(reader.get(self.base + "/purchasing")[1]["waiting"]), ["3"])
        pay.update(applies=[dict(document=3, amount="1")], request_id="p2")
        self.assertIn("Pay before delivery", keeper.post(self.base + "/payments", **pay)[1])
        self.assertEqual(keeper.post(self.base + "/payments", **pay, early=True), (201, True))
        self.assertEqual(self.owner.get(self.base + "/settings/data")[1]["purchasing"], dict(connected=True, available=False, site="prairie-test", error=None))
        self.assertEqual(self.connect(False)[0], 200)
        self.assertEqual(self.owner.get(self.base + "/purchasing")[0], 404)
        self.assertNotIn(b"data-orders", self.owner.get(self.base + "/")[1])
        self.assertEqual([h["rows"][0]["new"] for h in self.history() if h["action"] == "/purchasing/connect"], ["Off", "On"])

    def test_another_company_cannot_take_the_orders(self):
        other = self.join("other@example.com")
        base = "/c/" + other.post("/companies", name="Other", kind="sole", sells="both")[1]
        for browser, path in ((other, base), (self.owner, self.base)):
            status, message = browser.post(path + "/purchasing/connect", on=True)
            self.assertEqual((status, "more than one company" in message), (400, True))
        self.assertEqual(self.store.assign_app("purchasing", self.company), 'Acme "&" <Co>')
        self.assertEqual(self.owner.get(self.base + "/purchasing")[0], 200)
        self.assertEqual(other.get(base + "/purchasing")[0], 404)
        self.assertEqual(other.get(self.base + "/purchasing")[0], 404)
        self.assertEqual(other.post(base + "/purchasing/connect", on=False)[0], 200)
        self.assertEqual(self.owner.get(self.base + "/purchasing")[0], 200)
        self.store.assign_app("purchasing", "other")
        self.assertEqual(self.owner.get(self.base + "/purchasing")[0], 404)
        with self.assertRaisesRegex(ValueError, "No company"):
            self.store.assign_app("purchasing", "missing")

    def test_without_shared_files_nothing_is_offered(self):
        self.site.shared = None
        self.assertIsNone(self.owner.get(self.base + "/settings/data")[1]["purchasing"])
        self.assertEqual(self.connect()[0], 400)

    def test_settings_find_the_folder(self):
        root = self.root / "site"
        root.mkdir()
        find = lambda **env: online.shared_files(env.get)
        self.assertIsNone(find())
        self.assertIsNone(find(LEDGER_DATA_ROOT=str(root)))
        shutil.copy(Path(__file__).parent.parent / "docs" / "alignment" / "site.example.json", root / "site.json")
        box = find(LEDGER_DATA_ROOT=str(root))
        self.assertEqual((box.folder, box.site), (root / "outbox" / "purchasing", "prairie-test"))
        self.assertIsNone(find(LEDGER_DATA_ROOT=str(root / "Dropbox"), LEDGER_DATA="/own"))
        with self.assertRaises(ValueError):
            find(LEDGER_DATA_ROOT=str(root / "Dropbox"))


if __name__ == "__main__":
    unittest.main()
