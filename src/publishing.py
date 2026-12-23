"""Shares the bills for Purchasing Manager's orders, as described in docs/alignment/outbox.md, so it can show
which orders are billed and paid. Only bills for its orders are shared.

The files are the only record of what was shared, so a restored or replaced set of books can't disagree with them:
whatever differs is published as a new version.
"""
import hashlib
import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from . import billing, purchasing, quantities
    from .outbox import need, whole
else:
    import billing
    import purchasing
    import quantities
    from outbox import need, whole

SPEC = "0.2.1"
KIND = "vendor_invoice"
CURRENCY = "USD"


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
        key = hashlib.sha256(f"{company} {d['request_id']}".encode()).hexdigest()[:24]
        found[key] = dict(status=status, vendor=d["vendor"], vendor_number=d["number"], invoice_date=d["day"], due_date=d["due"],
                          total=d["total"], tax=d["tax"], paid=d["paid"], credited=d["credited"], currency=CURRENCY, lines=lines, key=key)
    return found


class Publisher:
    """Adds files to one folder. Only one Ledger may write to it."""

    def __init__(self, folder, site):
        self.folder, self.site = Path(folder), site
        self.guard, self.seen, self.error = threading.Lock(), {}, None

    def share(self, found, by):
        """Publish what changed. A problem is kept in error for Settings, and the next call tries again."""
        with self.guard:
            try:
                self.write(found, by)
                self.error = None
            except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
                self.error = str(error) if isinstance(error, ValueError) and not isinstance(error, (json.JSONDecodeError, UnicodeError)) \
                    else "The shared folder could not be read or written."

    def write(self, found, by):
        files, last = self.load()
        ids = {record["key"]: key for key, (_, record) in last.items()}
        number, changed = max((int(key[3:]) for key in last), default=0), []
        for key, record in found.items():
            name = ids.get(key)
            if name is None:
                number += 1
                name = f"VI-{number:04d}"
            changed.append((name, record))
        # A bill these books no longer have, for example after a restore, is withdrawn.
        changed += [(name, dict(record, status="void")) for name, (_, record) in last.items() if record["key"] not in found]
        at, rows = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), []
        for name, record in changed:
            rev, old = last.get(name, (0, None))
            record = {k: v for k, v in record.items() if k not in ("id", "updated_at", "updated_by")}
            if old is not None and record == {k: v for k, v in old.items() if k not in ("id", "updated_at", "updated_by")}:
                continue
            rows.append(dict(spec=SPEC, site=self.site, module="ledger", type=KIND, id=name, rev=rev + 1, at=at, by=by,
                             record=dict(record, id=name, updated_at=at, updated_by=by)))
        if not rows and files is not None:
            return
        files = files or []
        self.folder.mkdir(parents=True, exist_ok=True)
        if rows:
            content = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode()
            name = f"ledger.{KIND}.{len(files) + 1:06d}.jsonl"
            self.place(name, content)  # Replaces a file that was never listed, if Ledger stopped between the two steps.
            files = [*files, dict(name=name, bytes=len(content), sha256=hashlib.sha256(content).hexdigest(), records=len(rows))]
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
        """The files listed so far, or None before the first, and the newest version of each bill in them."""
        try:
            data = json.loads((self.folder / "manifest.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            need(not any(self.folder.glob("ledger.*.000002.jsonl")), "manifest.json is missing from the shared Ledger folder. Put it back, or rename the folder to start again.")
            return None, {}
        need(data["module"] == "ledger" and data["site"] == self.site, "The shared Ledger folder belongs to another site.")
        last = {}
        for n, entry in enumerate(data["files"], 1):
            name = entry["name"]
            need(name == f"ledger.{KIND}.{n:06d}.jsonl", "The shared Ledger folder lists a file this version doesn't know.")
            for row in self.rows(name, entry):
                need(re.fullmatch(r"VI-[0-9]{4,9}", row["id"], re.ASCII) and whole(row["rev"]), f"{name} holds a bill with no valid number.")
                if row["rev"] > last.get(row["id"], (0,))[0]:
                    last[row["id"]] = row["rev"], row["record"]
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
