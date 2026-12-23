"""Random everyday work, to check that every feature leaves the books agreeing with each other."""
import random
from datetime import date, timedelta

from src import app
from tests.test_sorting import Books


class Together(Books):
    def act(self, path, body):
        self.seq += 1
        return app.act(self.db, path, dict(body, request_id=f"r{self.seq}"))[1] < 400

    def day(self, most):
        return (date.today() - timedelta(days=self.random.randint(0, most))).isoformat()

    def money(self, most):
        return f"{self.random.randint(1, most * 100) / 100:.2f}"

    def pick(self, query):
        found = self.db.execute(query).fetchall()
        return self.random.choice(found)[0] if found else 1

    def step(self):
        pick, money, choice = self.pick, self.money, self.random.choice
        kind = choice(("document", "document", "payment", "credit", "void", "reverse", "entry", "repeat", "job"))
        document = pick("SELECT id FROM documents WHERE void_entry IS NULL")
        if kind == "document":
            invoice, taxed = choice((True, False)), choice((True, False))
            day = self.day(200)
            return kind, "/documents", dict(
                kind="invoice" if invoice else "bill", number=str(self.seq), party=choice(("Ann", "Bob", "Cy")), date=day, due=day,
                tax_rate=1 if invoice and taxed else None, job=choice((None, 1)),
                items=[dict(description="Work", code="4100" if invoice else "6100", quantity=choice(("1", "2.25", "0.33")), price=money(900),
                            taxable=invoice and taxed) for _ in range(choice((1, 2)))])
        if kind == "payment":
            return kind, "/payments", dict(document=document, amount=money(400), code="1000", date=self.day(60))
        if kind == "credit":
            return kind, "/credits", dict(document=document, date=self.day(9), code="1000", items=[dict(item=0, amount=money(500))])
        if kind == "void":
            return kind, "/void", dict(document=document, date=self.day(9))
        if kind == "reverse":
            return kind, "/reverse", dict(entry=pick(choice(("SELECT id FROM journal", "SELECT id FROM payments"))), date=self.day(9))
        if kind == "entry":
            value = money(90)
            return kind, "/entries", dict(date=self.day(200), description="Shop", lines=[dict(code="6000", debit=value, credit=""), dict(code="1000", debit="", credit=value)])
        if kind == "repeat":
            first = self.day(0)
            if self.act("/repeats", dict(action="start", document=document, every="month", terms=9, next=first)):
                key = self.db.execute("SELECT max(id) FROM repeats").fetchone()[0]
                return kind, "/repeats", dict(action="post", invoices=[dict(id=key, next=first, date=first, number=f"R{self.seq}")])
        return "job", "/jobs", dict(entries=[pick("SELECT id FROM journal")], job=choice((1, None)))

    def check(self):
        books = app.snapshot(self.db)
        balance = {a["code"]: int(a["balance"]) for a in books["accounts"]}
        self.assertEqual(sum(balance.values()), 0)
        for entry in books["entries"]:
            self.assertEqual(sum(int(line["cents"]) for line in entry["lines"]), 0)
        owed, tax = dict(invoice=0, bill=0), 0
        for d in books["documents"]:
            if d["void_entry"]:
                self.assertFalse(d["payments"] or d["credits"])
                continue
            left = int(d["total"]) - sum(int(p["cents"]) for p in d["payments"]) - sum(int(c["cents"]) - int(c["refund"]) for c in d["credits"])
            self.assertGreaterEqual(left, 0)
            owed[d["kind"]] += left
            tax += int(d["tax"]) - sum(int(c["tax"]) for c in d["credits"])
        self.assertEqual((balance["1100"], balance["2000"], balance.get("2200", 0)), (owed["invoice"], -owed["bill"], -tax))

    def test_the_books_always_agree(self):
        for seed in range(3):
            with self.subTest(seed=seed):
                self.setUp()
                self.random, done = random.Random(seed), set()
                self.assertTrue(self.act("/tax-rates", dict(name="TX", percent="8.25")))
                self.assertTrue(self.act("/jobs", dict(name="Kitchen")))
                for _ in range(400):
                    kind, path, body = self.step()
                    if self.act(path, body):
                        done.add(kind)
                    if self.seq % 20 == 0:
                        self.check()
                self.check()
                self.assertEqual(len(done), 8, done)  # Every kind of work got through at least once.
