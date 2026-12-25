"""Shares records with the other apps, as described in docs/alignment/outbox.md: the bills for Purchasing Manager's
orders, so it can show which are billed and paid, the payments on those bills, which Operations checks against them, the
budgets someone chose to share, which Production Demand Desk plans with, and customers, which sharing.py supplies. Bills without an order, and their payments, are not shared.

The files are the only record of what was shared, so a restored or replaced set of books can't disagree with them:
whatever differs is published as a new version.

books.json, beside those files, answers three questions for Operations without sharing the records behind them: whether the
unpaid bills add up to accounts payable, what the inventory account holds, and which shipments still need an invoice.
It is a summary of today and not a record, so it is replaced when it changes and manifest.json doesn't list it.
"""
import hashlib
import json
import os
import re
import threading
from datetime import date, datetime, timezone
from pathlib import Path

if __package__:
    from . import billing, purchasing, quantities, shipping
    from .outbox import need, whole
else:
    import billing
    import purchasing
    import quantities
    import shipping
    from outbox import need, whole

SPEC = "0.2.3"
KIND = "vendor_invoice"
PAYMENT = "payment"
BUDGET = "budget"
BOOKS = "books"
PREFIXES = {KIND: "VI", PAYMENT: "PAY", BUDGET: "BUD", "customer": "CUS"}
CURRENCY = "USD"


def stable(*parts):
    """A key that stays the same for as long as the record exists. Journal numbers can be used again after a restore."""
    return hashlib.sha256(" ".join(parts).encode()).hexdigest()[:24]


def bills(db, company, shared):
    """Every bill for an order in the shared format, by a key that stays the same for as long as the bill exists."""
    waiting, orders, found = purchasing.waiting(db, shared), shared["records"]["purchase_order"], {}
    linked = {(r["document"], r["item"]): r for r in purchasing.rows(db)}
    for d in db.execute(f"""SELECT d.*, j.day, j.request_id, c.vendor, {billing.PAID} paid, {billing.CREDITED} credited
            FROM documents d JOIN journal j ON j.id=d.id JOIN contacts c ON c.id=d.contact
            WHERE d.id IN (SELECT document FROM bill_orders) ORDER BY d.id""").fetchall():
        lines = []
        for n, i in enumerate(db.execute("SELECT * FROM document_items WHERE document=? ORDER BY rowid", (d["id"],))):
            link = linked.get((d["id"], n))
            order = orders.get(link["purchase_order"]) if link else None
            source = next((l for l in order["lines"] if l["line"] == link["line"]), None) if order else None
            # Hours and other parts of a unit are only ever extra charges, so they are shared as one charge.
            part = i["per"] != 1
            lines.append(dict(line=n + 1, description=i["description"], qty=1 if part else i["quantity"], price=quantities.amount(i) if part else i["price"],
                              account=i["code"], purchase_order=link and link["purchase_order"], po_line=link and link["line"],
                              mr=source and source["mr"]))
        short = waiting.get(d["id"])
        balance = d["total"] - d["paid"] - d["credited"]
        status = ("void" if d["void_entry"] else "paid" if balance <= 0 else "partially_paid" if d["paid"] > 0
                  else "on_hold" if short and any(w["short"] is None for w in short) else "awaiting_delivery" if short else "approved")
        key = stable(company, d["request_id"])
        found[key] = dict(status=status, vendor=d["vendor"], vendor_number=d["number"], invoice_date=d["day"], due_date=d["due"],
                          total=d["total"], tax=d["tax"], paid=d["paid"], credited=d["credited"], currency=CURRENCY, lines=lines, key=key)
    return found


def payments(db, company):
    """Every payment on a bill for an order. One that covers several bills is shared once for each, with the part it paid.
    vendor_invoice holds the bill's key until share() knows its number. Nobody approves payments in Ledger, so approved_by is empty."""
    found = {}
    for p in db.execute("""SELECT p.*, j.day, j.request_id, b.request_id bill,
            EXISTS(SELECT 1 FROM bank_matches m JOIN statements s ON s.id=m.statement
                   WHERE m.entry=p.id AND s.code=p.code AND s.finished IS NOT NULL) cleared
            FROM (SELECT id,document,code,cents,0 undone FROM payments UNION ALL SELECT id,document,code,cents,1 FROM undone_payments) p
            JOIN journal j ON j.id=p.id JOIN journal b ON b.id=p.document
            WHERE p.document IN (SELECT document FROM bill_orders) ORDER BY p.id,p.document"""):
        key = stable(company, p["request_id"], p["bill"])
        found[key] = dict(status="void" if p["undone"] else "reconciled" if p["cleared"] else "recorded", vendor_invoice=stable(company, p["bill"]),
                          amount=p["cents"], currency=CURRENCY, account=p["code"], payment_date=p["day"], proposed_by=None, approved_by=None, key=key)
    return found


def budgets(db, company):
    """Every budget someone chose to share. The shared rules list no statuses for budgets, so these use an item's: active or inactive."""
    return {stable(company, b["key"]): dict(status="active", account=b["code"], name=b["name"], period_start=b["start"], period_end=b["end"],
                                            amount=b["cents"], currency=CURRENCY, key=stable(company, b["key"]))
            for b in db.execute("SELECT b.*, a.name FROM budgets b JOIN accounts a ON a.code=b.code WHERE b.shared ORDER BY b.id")}


def totals(db, today=None):
    """What Operations compares with Purchasing Manager. Only the difference is given for payables, so nobody learns what is owed."""
    control = -db.execute("SELECT coalesce(sum(cents),0) FROM lines WHERE code='2000'").fetchone()[0]
    unpaid = db.execute(f"SELECT coalesce(sum(d.total-{billing.PAID}-{billing.CREDITED}),0) FROM documents d WHERE d.kind='bill' AND d.void_entry IS NULL").fetchone()[0]
    found = dict(payables=dict(difference=control - unpaid), inventory=None)
    # With several inventory accounts, nobody can tell which one holds the purchased stock.
    stock = db.execute("SELECT code FROM accounts WHERE kind='Asset' AND name LIKE '%inventory%'").fetchall()
    if len(stock) == 1:
        used, balance = db.execute("SELECT count(*),coalesce(sum(l.cents),0) FROM lines l JOIN journal j ON j.id=l.entry WHERE l.code=? AND j.day<=?",
                                   (stock[0]["code"], str(today or date.today()))).fetchone()
        if used:
            found["inventory"] = dict(account=stock[0]["code"], balance=balance)
    return found


def invoiced(db, shared):
    """Whether each shipment that left is settled: invoiced, returned before that, or closed by someone. One that needs checking is left out."""
    if shared.get("shipping_problems"):
        return dict(shipments=None)
    return dict(shipments=dict(settled={s["id"]: bool(s["closed"]) or not s["to_invoice"] for s in shipping.shipments(db, shared)["shipments"]
                                        if not s["cancelled"] and not s["problem"]}))


def numbered(found, last, prefix, gone="void"):
    """The records to share by number. One these books no longer have, for example after a restore, is withdrawn."""
    ids, number = {record["key"]: key for key, (_, record) in last.items()}, max((int(key.split("-")[1]) for key in last), default=0)
    changed = {}
    for key, record in found.items():
        if key not in ids:
            number += 1
        changed[ids.get(key) or f"{prefix}-{number:04d}"] = record
    return changed | {name: dict(record, status=gone) for name, (_, record) in last.items() if record["key"] not in found}


class Publisher:
    """Adds files to one folder. Only one Ledger may write to it."""

    def __init__(self, folder, site):
        self.folder, self.site = Path(folder), site
        self.guard, self.seen, self.errors = threading.Lock(), {}, {}  # The problem with each kind, if any.

    def share(self, bills, payments, by):
        """Number bills first, then publish their changes and payments in one manifest."""
        numbers = {}

        def named(last):
            records = numbered(bills, last, PREFIXES[KIND])
            numbers.update({record["key"]: name for name, record in records.items()})
            return records

        def linked(last):
            paid = {key: dict(p, vendor_invoice=numbers[p["vendor_invoice"]]) for key, p in payments.items()}
            return numbered(paid, last, PREFIXES[PAYMENT])

        self._publish({KIND: named, PAYMENT: linked}, by)

    def share_budgets(self, budgets, by):
        self.publish(BUDGET, lambda last: numbered(budgets, last, PREFIXES[BUDGET], "inactive"), by)

    def publish(self, kind, records, by):
        """records takes the newest version of each shared before and returns all of them by number."""
        self._publish({kind: records}, by)

    def share_books(self, sections):
        """Replace these sections of books.json. None removes one."""
        self._attempt((BOOKS,), lambda: self.write_books(sections))

    def write_books(self, sections):
        path = self.folder / "books.json"
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
            need(not isinstance(old, dict) or old.get("site", self.site) == self.site, "The shared Ledger folder belongs to another site.")
        except (FileNotFoundError, json.JSONDecodeError, UnicodeError):
            old = None
        held = old if isinstance(old, dict) else {}
        # The date says when the books were last looked at, so an unchanged summary is written again once a day.
        changed = {name: section and dict(section, as_of=str(date.today())) for name, section in sections.items()}
        new = {name: section for name in ("payables", "inventory", "shipments") if (section := changed.get(name, held.get(name)))}
        if not new and not path.exists():
            return
        new = dict(spec=SPEC, site=self.site, module="ledger", currency=CURRENCY, **new)
        if new != old:
            self.folder.mkdir(parents=True, exist_ok=True)
            self.place("books.json", json.dumps(new, indent=1).encode())

    def _publish(self, sources, by):
        """Run the sources in order."""
        self._attempt(sources, lambda: self.write(sources, by))

    def _attempt(self, sources, write):
        """One at a time. A problem is kept for Settings until the next successful attempt."""
        with self.guard:
            try:
                write()
                problem = None
            except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
                problem = str(error) if isinstance(error, ValueError) and not isinstance(error, (json.JSONDecodeError, UnicodeError)) \
                    else "The shared folder could not be read or written."
            self.errors.update(dict.fromkeys(sources, problem))

    def write(self, sources, by):
        files, last = self.load()
        if files is None:
            # A restart with two unlisted batches and no manifest would look like a lost manifest.
            self.folder.mkdir(parents=True, exist_ok=True)
            files = []
            self.manifest(files)
        before = len(files)
        at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        for kind, records in sources.items():
            rows = self.changes(kind, records, last[kind], at, by)
            if not rows:
                continue
            content = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode()
            name = f"ledger.{kind}.{sum(f['name'].startswith(f'ledger.{kind}.') for f in files) + 1:06d}.jsonl"
            self.place(name, content)  # A retry replaces only batches the manifest never listed.
            files.append(dict(name=name, bytes=len(content), sha256=hashlib.sha256(content).hexdigest(), records=len(rows)))
        if len(files) != before:
            self.manifest(files)

    def changes(self, kind, records, last, at, by):
        rows = []
        for name, record in records(last).items():
            rev, old = last.get(name, (0, None))
            record = {k: v for k, v in record.items() if k not in ("id", "updated_at", "updated_by")}
            if old is not None and record == {k: v for k, v in old.items() if k not in ("id", "updated_at", "updated_by")}:
                continue
            rows.append(dict(spec=SPEC, site=self.site, module="ledger", type=kind, id=name, rev=rev + 1, at=at, by=by,
                             record=dict(record, id=name, updated_at=at, updated_by=by)))
        return rows

    def manifest(self, files):
        self.place("manifest.json", json.dumps(dict(spec=SPEC, site=self.site, module="ledger", files=files), indent=1).encode())

    def place(self, name, content):
        """Readers ignore .partial files, so they never see half a file."""
        partial = self.folder / (name + ".partial")
        with open(partial, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.replace(partial, self.folder / name)

    def load(self):
        """The files listed so far, or None before the first, and the newest version of each record in them, by kind."""
        try:
            data = json.loads((self.folder / "manifest.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            need(len(list(self.folder.glob("ledger.*.jsonl"))) < 2, "manifest.json is missing from the shared Ledger folder. Put it back, or rename the folder to start again.")
            return None, {kind: {} for kind in PREFIXES}
        need(data["module"] == "ledger" and data["site"] == self.site, "The shared Ledger folder belongs to another site.")
        last, count = {kind: {} for kind in PREFIXES}, dict.fromkeys(PREFIXES, 0)
        for entry in data["files"]:
            name = entry["name"]
            kind = name.split(".")[1]
            need(kind in PREFIXES, "The shared Ledger folder lists a file this version doesn't know.")
            count[kind] += 1
            need(name == f"ledger.{kind}.{count[kind]:06d}.jsonl", "The shared Ledger folder lists a file this version doesn't know.")
            for row in self.rows(name, entry):
                need(re.fullmatch(PREFIXES[kind] + "-[0-9]{4,9}", row["id"], re.ASCII) and whole(row["rev"]), f"{name} holds a record with no valid number.")
                if row["rev"] > last[kind].get(row["id"], (0,))[0]:
                    last[kind][row["id"]] = row["rev"], row["record"]
        return data["files"], last

    def rows(self, name, entry):
        path = self.folder / name
        try:
            stat = path.stat()
        except FileNotFoundError:
            raise ValueError(f"{name} is missing from the shared Ledger folder. Put it back, or rename the folder to start again.") from None
        mark = entry["sha256"], stat.st_size, stat.st_mtime_ns
        if self.seen.get(name, (None,))[0] != mark:
            content = path.read_bytes()
            need(hashlib.sha256(content).hexdigest() == entry["sha256"],
                 f"{name} was changed after it was shared. Put the original back, or rename the shared Ledger folder to start again.")
            self.seen[name] = mark, [json.loads(line) for line in content.decode().removesuffix("\n").split("\n")]
        return self.seen[name][1]
