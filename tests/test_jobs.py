from src import app
from tests.test_sorting import Books


class Jobs(Books):
    def on(self):
        return {r["entry"]: r["job"] for r in app.snapshot(self.db)["entry_jobs"]}

    def job(self, name="Kitchen", **more):
        self.send("/jobs", dict(name=name, **more))
        return self.db.execute("SELECT max(id) FROM jobs").fetchone()[0]

    def invoice(self, number="1", status=201, **more):
        return self.send("/documents", dict(kind="invoice", number=number, party="Birch", date="2026-01-02", due="2026-02-01",
                                            items=[dict(description="Work", code="4100", quantity="1", price="50")], **more), status)

    def test_jobs_are_added_and_changed(self):
        self.document("invoice", "9", "50")
        customer = app.snapshot(self.db)["contacts"][0]["id"]
        key = self.job(contact=customer)
        self.assertIn("already exists", self.send("/jobs", dict(name="kitchen"), 400))
        self.assertIn("saved customer", self.send("/jobs", dict(name="Deck", contact=99), 400))
        self.assertIn("no longer", self.send("/jobs", dict(name="Deck", id=99), 400))
        self.send("/jobs", dict(id=key, name="Big kitchen", active=False))
        self.assertEqual(app.snapshot(self.db)["jobs"], [dict(id=key, name="Big kitchen", contact=None, active=0)])

    def test_documents_and_entries_go_on_a_job(self):
        key, other = self.job(), self.job("Deck")
        self.invoice(job=key)
        self.assertEqual(self.on(), {1: key})
        self.assertIn("on the list", self.invoice("2", 400, job=99))
        self.assertEqual(len(app.snapshot(self.db)["documents"]), 1)
        self.send("/entries", dict(date="2026-01-03", description="Wood", lines=[dict(code="6000", debit="9", credit=""), dict(code="1000", debit="", credit="9")]))
        self.send("/close", dict(through="2026-01-10"))
        self.send("/jobs", dict(entries=[1, 2], job=other))
        self.assertEqual(self.on(), {1: other, 2: other})
        self.send("/jobs", dict(entries=[1], job=None))
        self.assertEqual(self.on(), {2: other})

    def test_refuses_what_has_no_profit_or_follows_another(self):
        key = self.job()
        self.invoice()
        self.send("/payments", dict(document=1, amount="50", code="1000", date="2026-01-04"))
        self.assertIn("no income or cost", self.send("/jobs", dict(entries=[1, 2], job=key), 400))
        self.assertEqual(self.on(), {})
        self.send("/reverse", dict(entry=2, date="2026-01-04"))
        self.send("/void", dict(document=1, date="2026-01-05"))
        self.assertIn("follows", self.send("/jobs", dict(entries=[4], job=key), 400))
        for bad in ([], [True], ["1"], 1, [2**70]):
            self.assertIn("1–500", self.send("/jobs", dict(entries=bad, job=key), 400))
        self.assertIn("on the list", self.send("/jobs", dict(entries=[1], job="1"), 400))

    def test_a_repeating_invoice_keeps_its_job_until_it_is_finished(self):
        key = self.job()
        self.invoice(job=key)
        self.send("/repeats", dict(action="start", document=1, every="month", terms=30, next="2026-02-02"))
        self.send("/repeats", dict(action="post", invoices=[dict(id=1, next="2026-02-02", date="2026-02-02", number="2")]))
        self.send("/jobs", dict(id=key, name="Kitchen", active=False))
        self.send("/repeats", dict(action="post", invoices=[dict(id=1, next="2026-03-02", date="2026-03-02", number="3")]))
        self.assertEqual(self.on(), {1: key, 2: key})
