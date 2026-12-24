"""Made-up books for one busy small business (Fernhill Joinery), from January 1 last year to today.

fill(db) posts everything through the app's own checks, so the books are ones that a person could have entered.
"""
import random
import re
from calendar import monthrange
from contextlib import closing
from datetime import date, timedelta

from src import app, bank

TODAY = date.today()
FIRST = date(TODAY.year - 1, 1, 1)
JOBS_FROM = TODAY.replace(day=1) - timedelta(days=200)


def dollars(cents):
    return f"{cents // 100}.{cents % 100:02d}"


def email(name):
    return re.sub(r"\W", "", name.lower().removeprefix("the ")) + "@example.com"


class Books:
    def __init__(self, db):
        self.db, self.n, self.pick = db, 0, random.Random(7)

    def do(self, path, **body):
        self.n += 1
        body.setdefault("request_id", f"sample-{self.n}")
        reply, status, _ = app.act(self.db, path, body)
        if status >= 300:
            raise SystemExit(f"{path} {body}: {reply}")
        return reply

    def id(self, table, **where):
        test = " AND ".join(f"{k}=?" for k in where)
        return self.db.execute(f"SELECT id FROM {table} WHERE {test}", tuple(where.values())).fetchone()[0]


CUSTOMERS = [("Harbor Street Cafe", 30, 3), ("Linden Architects", 30, 5), ("Marlow Dental Group", 45, 3), ("The Quarry Hotel", 45, 5),
             ("Oakridge Homes", 30, 6), ("Bellwether Books", 15, 2), ("J. and R. Alvarez", 15, 2), ("Pine Hollow School", 30, 2),
             ("Copperline Brewing", 30, 3), ("Sutton Family", 15, 2), ("Northgate Realty", 30, 3), ("Willow Creek Clinic", 45, 2)]
VENDORS = [("Tall Timber Supply", 30), ("Keystone Hardware", 30), ("Brightline Finishes", 15), ("Mill Road Properties", 5),
           ("City Power and Water", 20), ("Guardrail Insurance", 20), ("Tomas Reyes Installations", 15), ("Hannah Cole Upholstery", 15),
           ("Signal Post Marketing", 30), ("Ledger and Oak CPAs", 30)]
WORK = [("Kitchen cabinets, shaker oak", "4000", 780000, 1650000, True), ("Walnut dining table", "4000", 340000, 620000, True),
        ("Reception desk", "4000", 420000, 910000, True), ("Built-in bookcases", "4000", 360000, 840000, True),
        ("Restaurant banquette seating", "4000", 510000, 1180000, True), ("Installation labor", "4100", 90000, 310000, False),
        ("Design and drawings", "4100", 60000, 240000, False), ("Refinishing and repair", "4100", 45000, 190000, False)]
# The jobs, and how much of each one's income goes on materials and other people's work. One of them loses money.
JOBS = (("Quarry Hotel lobby", "The Quarry Hotel", .55), ("Alvarez kitchen", "J. and R. Alvarez", .46), ("Harbor Street fit-out", "Harbor Street Cafe", 1.15),
        ("Marlow reception", "Marlow Dental Group", .5), ("Oakridge show home", "Oakridge Homes", .43), ("Copperline taproom", "Copperline Brewing", .62))
SEASON = [.80, .84, .95, 1.0, 1.06, 1.08, .98, .93, 1.05, 1.12, 1.16, 1.02]


def months():
    y, m = FIRST.year, FIRST.month
    while (y, m) <= (TODAY.year, TODAY.month):
        yield date(y, m, 1)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def fill(db):
    b, rnd, small = Books(db), random.Random(11), random.Random(5)
    eve = FIRST - timedelta(days=1)
    for name, percent in (("State and county", "7.25"),):
        b.do("/tax-rates", name=name, percent=percent)
    for i, (name, terms, _) in enumerate(CUSTOMERS):
        b.do("/contacts", kind="customer", id=None, name=name, email=email(name), phone=f"(555) 010-{i + 11:04d}",
             address=f"{120 + i * 14} Front Street\nRiverton, ST 00000", terms=terms, exempt=name == "Pine Hollow School")
    for i, (name, terms) in enumerate(VENDORS):
        b.do("/contacts", kind="vendor", id=None, name=name, email=email(name), phone="", address=f"{40 + i * 9} Depot Road\nRiverton, ST 00000",
             terms=terms, contractor=name.split()[0] in ("Tomas", "Hannah"))
    b.do("/letterhead", name="Fernhill Joinery", address="18 Mill Road\nRiverton, ST 00000", email="hello@example.com", phone="(555) 010-0100",
         payment="Bank transfer to Fernhill Joinery, account ending 0042.\nChecks payable to Fernhill Joinery.")
    b.do("/opening", date=eve.isoformat(), offset="3000", documents=[
        dict(kind="invoice", number="INV-0998", party="Oakridge Homes", issued=(eve - timedelta(days=20)).isoformat(), due=(eve + timedelta(days=10)).isoformat(), amount="11800.00"),
        dict(kind="bill", number="TT-3310", party="Tall Timber Supply", issued=(eve - timedelta(days=9)).isoformat(), due=(eve + timedelta(days=21)).isoformat(), amount="4260.00")],
        lines=[dict(code=c, debit=d, credit=k) for c, d, k in (("1000", "38400.00", ""), ("1050", "15000.00", ""), ("1200", "21500.00", ""), ("1500", "64000.00", ""),
               ("1590", "", "18500.00"), ("2100", "", "1940.00"), ("2500", "", "42000.00"))])

    jobs, share = {}, {}
    for name, party, part in JOBS:
        b.do("/jobs", name=name, contact=b.id("contacts", kind="customer", name=party))
        jobs[party], share[party] = b.id("jobs", name=name), part
    earned, spent = dict.fromkeys(jobs, 0), dict.fromkeys(jobs, 0)

    def job_for(day, cents):
        """The job a cost belongs to: the one with the most of its share still to spend."""
        busy = [p for p in jobs if earned[p]] if JOBS_FROM <= day <= TODAY else []
        if not busy:
            return None
        party = min(busy, key=lambda p: (spent[p] + cents) / (earned[p] * share[p]))
        spent[party] += cents
        return jobs[party]

    events, number = [], 1000   # (day, order, function), so entries post in date order.

    def on(day, order, call):
        if day <= TODAY:
            events.append((day, order, len(events), call))

    def invoice(day, party, items):
        nonlocal number
        number += 1
        no, terms = f"INV-{number}", next(t for n, t, _ in CUSTOMERS if n == party)
        due = day + timedelta(days=terms)
        exempt = party == "Pine Hollow School"
        job = jobs.get(party) if day >= JOBS_FROM else None
        if job and day <= TODAY:
            earned[party] += sum(p for _, _, p, _ in items)
        items = [dict(description=d, code=c, quantity="1", price=dollars(p), taxable=t and not exempt) for d, c, p, t in items]
        taxed = any(i["taxable"] for i in items)
        on(day, 0, lambda: b.do("/documents", kind="invoice", number=no, party=party, date=day.isoformat(), due=due.isoformat(), items=items,
                                tax_rate=1 if taxed else None, job=job))
        slow = rnd.random()
        wait = terms + (rnd.randint(-12, 2) if slow < .72 else rnd.randint(3, 24) if slow < .93 else rnd.randint(30, 75))
        paid = day + timedelta(days=max(2, wait))

        def pay():
            key = b.id("documents", number=no)
            total = db.execute("SELECT total FROM documents WHERE id=?", (key,)).fetchone()[0]
            b.do("/payments", document=key, code="1000", date=paid.isoformat(), amount=dollars(total), reference=f"ACH {no[4:]}")
        if day < TODAY - timedelta(days=60) and paid > TODAY - timedelta(days=3):
            paid = TODAY - timedelta(days=9)
        overdue = (TODAY - due).days
        slot = next((w for w in late if w[0] <= overdue <= w[1]), None)
        if slot:
            late.remove(slot)
            if slot[0] == 33:   # Half of this one has been paid.
                half = TODAY - timedelta(days=21)
                on(half, 2, lambda: b.do("/payments", document=b.id("documents", number=no), code="1000", date=half.isoformat(), amount="2500.00", reference="Deposit"))
            return
        if overdue > 0:   # Anything else overdue was paid in the end.
            paid = min(paid, TODAY - timedelta(days=1))
        on(max(paid, day), 2, pay)

    def bill(day, party, no, items, job=False, code="1000"):
        terms = next(t for n, t in VENDORS if n == party)
        due = day + timedelta(days=terms)
        job = job_for(day, sum(p for *_, p in items)) if job else None
        items = [dict(description=d, code=c, quantity="1", price=dollars(p)) for d, c, p in items]
        on(day, 1, lambda: b.do("/documents", kind="bill", number=no, party=party, date=day.isoformat(), due=due.isoformat(), items=items, job=job))
        paid = due - timedelta(days=rnd.randint(0, 6))

        def pay():
            key = db.execute("SELECT d.id FROM documents d JOIN contacts c ON c.id=d.contact WHERE d.number=? AND c.name=?", (no, party)).fetchone()[0]
            b.do("/payments", document=key, code=code, date=max(paid, day).isoformat(), amount=dollars(sum(round(float(i["price"]) * 100) for i in items)), reference=f"{no}")
        on(max(paid, day), 3, pay)

    def entry(day, memo, *lines):
        rows = [dict(code=c, debit=dollars(v) if v > 0 else "", credit=dollars(-v) if v < 0 else "") for c, v in lines]
        on(day, 2, lambda: b.do("/entries", date=day.isoformat(), description=memo, lines=rows))

    def settle(day, number, amount):
        on(day, 2, lambda: b.do("/payments", document=b.id("documents", number=number), code="1000", date=day.isoformat(), amount=amount, reference="Check 1180"))
    settle(FIRST + timedelta(days=11), "INV-0998", "11800.00")
    settle(FIRST + timedelta(days=17), "TT-3310", "4260.00")

    late = [(5, 20), (33, 52), (64, 86)]   # Days overdue to leave one unpaid invoice in, for each group of lateness.
    weights = [w for *_, w in CUSTOMERS]
    for i, start in enumerate(months()):
        growth = (1 + .013 * i) * SEASON[start.month - 1] * rnd.uniform(.94, 1.07)
        last = monthrange(start.year, start.month)[1]
        at = lambda d: start.replace(day=min(d, last))
        sold = target = round(5150000 * growth)
        while sold > 0:
            party = rnd.choices([c[0] for c in CUSTOMERS], weights)[0]
            what = rnd.choice(WORK[:5])
            items = [(what[0], what[1], rnd.randrange(what[2], what[3], 2500), what[4])]
            if rnd.random() < .7:
                more = rnd.choice(WORK[5:])
                items.append((more[0], more[1], rnd.randrange(more[2], more[3], 2500), more[4]))
            invoice(at(rnd.randint(1, 27)), party, items)
            sold -= sum(p for _, _, p, _ in items)
        tag = f"{start:%y%m}"
        made = target - sold
        wood, metal = round(made * rnd.uniform(.22, .26)), round(made * rnd.uniform(.055, .075))
        bill(at(4), "Tall Timber Supply", f"TT-{tag}A", [("Oak, walnut and birch ply", "5000", wood * 6 // 10)], job=True)
        bill(at(18), "Tall Timber Supply", f"TT-{tag}B", [("Hardwood order", "5000", wood * 4 // 10)], job=True)
        bill(at(9), "Keystone Hardware", f"KH-{tag}", [("Hinges, runners and fixings", "5000", metal)], code="2100")
        bill(at(13), "Brightline Finishes", f"BF-{tag}", [("Oils, lacquer and abrasives", "5000", round(made * rnd.uniform(.025, .035)))])
        bill(at(1), "Mill Road Properties", f"Rent {start:%b %Y}", [("Workshop rent", "6000", 385000 if start.year == FIRST.year else 398000)])
        bill(at(11), "City Power and Water", f"CP-{tag}", [("Power and water", "6200", round(46000 * (1.35 if start.month in (12, 1, 2) else .95) * rnd.uniform(.93, 1.08)))])
        bill(at(15), "Guardrail Insurance", f"GI-{tag}", [("Business insurance", "6250", 71500)])
        bill(at(20), "Tomas Reyes Installations", f"TR-{tag}", [("On-site installation", "5000", round(made * rnd.uniform(.05, .075)))], job=True)
        if i % 2:
            bill(at(22), "Hannah Cole Upholstery", f"HC-{tag}", [("Banquette upholstery", "5000", round(made * rnd.uniform(.03, .05)))], job=True)
        bill(at(6), "Signal Post Marketing", f"SP-{tag}", [("Website and local ads", "6300", rnd.randrange(80000, 165000, 500))], code="2100")
        if start.month in (3, 6, 9, 12):
            bill(at(17), "Ledger and Oak CPAs", f"LO-{tag}", [("Quarterly bookkeeping review", "6350", 92500)])
        pay = round(1690000 * (1.0 if i < 8 else 1.07 if i < 16 else 1.15))
        for d in (15, last):
            entry(at(d), "Wages", ("6500", pay // 2), ("1000", -(pay // 2)))
            entry(at(d), "Payroll taxes", ("6550", pay * 4 // 100), ("1000", -(pay * 4 // 100)))
        entry(at(5), "Design software", ("6400", 23900), ("2100", -23900))
        fuel = rnd.randrange(18000, 52000, 100)
        entry(at(rnd.randint(7, 25)), "Site visits and fuel", ("6600", fuel), ("2100", -fuel))
        fix = rnd.randrange(9000, 78000, 100)
        entry(at(rnd.randint(7, 25)), "Machine servicing", ("6700", fix), ("2100", -fix))
        entry(at(27), "Card fees", ("6450", round(made * .004)), ("1000", -round(made * .004)))
        entry(at(28), "Loan payment", ("2500", 98000), ("6800", max(6000, 26000 - 650 * i)), ("1000", -98000 - max(6000, 26000 - 650 * i)))
        entry(at(last), "Depreciation", ("6850", 91000), ("1590", -91000))
        entry(at(25), "Owner's draw", ("3100", 560000), ("1000", -560000))
        if (start.year, start.month) < (TODAY.year, TODAY.month):   # Sorted from the bank file each month, so Ledger has learned where they go.
            fuel, interest = small.randrange(3800, 7900), small.randrange(700, 1300)
            entry(at(8), "HARBOR FUEL 5521 RIVERTON", ("6600", fuel), ("1000", -fuel))
            entry(at(19), "CLOUDSKETCH SUBSCRIPTION", ("6400", 4900), ("1000", -4900))
            entry(at(last), "INTEREST PAID", ("1000", interest), ("4900", -interest))
        if i:
            on(at(12), 4, lambda d=at(12): pay_card(d))
        if start.month in (1, 4, 7, 10):
            on(at(20), 4, lambda d=at(20): pay_tax(d))
        if start.month == 9:
            cost = 1465000 if start.year == FIRST.year else 1890000
            entry(at(10), "Panel saw" if start.year == FIRST.year else "CNC router deposit", ("1500", cost), ("1000", -cost))
        if start.month in (6, 11):
            entry(at(26), "Transfer to savings", ("1050", 600000), ("1000", -600000))

    def balance(code, day):
        return db.execute("SELECT coalesce(sum(cents),0) FROM lines l JOIN journal j ON j.id=l.entry WHERE l.code=? AND j.day<=?", (code, day.isoformat())).fetchone()[0]

    def pay_card(day):
        owed = -balance("2100", day - timedelta(days=8))
        if owed > 0:
            b.do("/entries", date=day.isoformat(), description="Credit card payment", lines=[dict(code="2100", debit=dollars(owed), credit=""), dict(code="1000", debit="", credit=dollars(owed))])

    def pay_tax(day):
        owed = -balance("2200", day - timedelta(days=20))
        if owed > 0:
            b.do("/entries", date=day.isoformat(), description="Sales tax payment", lines=[dict(code="2200", debit=dollars(owed), credit=""), dict(code="1000", debit="", credit=dollars(owed))])
    for *_, call in sorted(events, key=lambda e: e[:3]):
        call()

    year = TODAY.year
    for code, amount in (("5000", "330000.00"), ("6500", "232000.00"), ("6000", "47800.00"), ("6300", "14000.00"), ("6700", "5200.00"), ("6600", "4800.00"), ("1500", "30000.00")):
        b.do("/budgets", id=None, code=code, start=f"{year}-01-01", end=f"{year}-12-31", amount=amount, shared=False)

    for n, (party, what, price, days) in enumerate((("Northgate Realty", "Meeting room table", 685000, 9), ("Linden Architects", "Model display cases", 412000, 16),
                                                    ("Willow Creek Clinic", "Waiting room bench seating", 938000, 4), ("Sutton Family", "Fitted wardrobe", 524000, 47)), 1):
        day = TODAY - timedelta(days=days)
        b.do("/estimates", number=f"EST-{40 + n}", party=party, date=day.isoformat(), due=(day + timedelta(days=30)).isoformat(),
             items=[dict(description=what, code="4000", quantity="1", price=dollars(price), taxable=True)], tax_rate=1)
    rent = db.execute("SELECT id FROM documents WHERE number LIKE 'Rent%' ORDER BY id DESC LIMIT 1").fetchone()[0]
    soon = (TODAY.replace(day=1) + timedelta(days=32)).replace(day=1)
    b.do("/repeats", action="start", document=rent, every="month", next=soon.isoformat(), terms=5)
    reconcile(b, db)


# What a bank calls the things that Ledger calls something else.
AT_THE_BANK = {"Wages": "PAYROLL DIRECT DEPOSIT", "Payroll taxes": "PAYROLL TAX PAYMENT", "Card fees": "MERCHANT CARD FEES", "Loan payment": "LOAN PAYMENT AUTO DEBIT",
               "Owner's draw": "ONLINE TRANSFER TO R HALE", "Credit card payment": "CARD PAYMENT THANK YOU", "Sales tax payment": "STATE SALES TAX WEB PAYMENT"}


def bank_words(memo, cents):
    kind, _, party = memo.rpartition(" · ")
    if kind.startswith("Payment"):
        return re.sub(r"[^A-Z0-9 ]", "", f"ACH {'CREDIT' if cents > 0 else 'DEBIT'} {party.upper()}")
    return AT_THE_BANK.get(memo, memo.upper())


def reconcile(b, db):
    """Bank statements for checking: finished ones up to last month, then a draft with a few purchases to sort."""
    def rows(start, end):
        return list(db.execute("""SELECT j.id, j.day, j.memo, l.cents FROM lines l JOIN journal j ON j.id=l.entry LEFT JOIN opening_entries o ON o.entry=j.id
                                  WHERE l.code='1000' AND j.day BETWEEN ? AND ? AND o.entry IS NULL ORDER BY j.day, j.id""", (start.isoformat(), end.isoformat())))
    this = TODAY.replace(day=1)
    parts = [(FIRST, date(FIRST.year, 12, 31)), (date(TODAY.year, 1, 1), (this - timedelta(days=1)))] if this > date(TODAY.year, 1, 1) else [(FIRST, date(FIRST.year, 12, 31))]
    opening = db.execute("SELECT sum(cents) FROM lines l JOIN opening_entries o ON o.entry=l.entry WHERE l.code='1000'").fetchone()[0]
    show = lambda c: ("-" if c < 0 else "") + dollars(abs(c))

    def ask(action, **body):
        reply, status, _ = app.act(db, "/bank", dict(action=action, code="1000", **body))
        if status >= 300:
            raise SystemExit(f"{action}: {reply}")
        return reply
    for start, end in parts + [(this, TODAY)]:
        found = rows(start, end)
        extra = []
        if start == this:
            found = found[:-3] if len(found) > 6 else found
            day = lambda n: max(this, TODAY - timedelta(days=n)).isoformat()
            extra = [(day(6), "HARBOR FUEL 5521 RIVERTON", -6418), (day(5), "CITY TOOL RENTAL #4402", -18450), (day(4), "CORNER BAKERY CATERING", -8675),
                     (day(3), "CLOUDSKETCH SUBSCRIPTION", -4900), (day(2), "INTEREST PAID", 1163)]
        total = sum(r["cents"] for r in found) + sum(c for *_, c in extra)
        text = "Date,Description,Amount,Transaction ID\n" + "".join(f'{r["day"]},"{bank_words(r["memo"], r["cents"])}",{show(r["cents"])},E{r["id"]}\n' for r in found) \
            + "".join(f'{d},"{m}",{show(c)},X{i}\n' for i, (d, m, c) in enumerate(extra))
        ask("import", start=start.isoformat(), end=end.isoformat(), opening=show(opening), ending=show(opening + total), order="MDY", csv=text, keep=True)
        key = db.execute("SELECT max(id) FROM statements").fetchone()[0]
        with db:
            db.execute("UPDATE bank_rows SET entry=CAST(substr(ref,2) AS INTEGER) WHERE statement=? AND ref LIKE 'E%'", (key,))
        if start == FIRST:
            for r in list(db.execute("SELECT l.entry FROM lines l JOIN opening_entries o ON o.entry=l.entry WHERE l.code='1000'")):
                ask("opening", id=key, entry=r[0])
        if not extra:
            ask("finish", id=key)
        opening += total
