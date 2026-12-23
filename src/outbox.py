"""Reads the files the other apps share, as described in docs/alignment/outbox.md.

Nothing here writes to the folder. A file that breaks a rule is refused whole, along with any later
file of the same type, because a change could be missing between them.
"""
import hashlib
import json
import re
import threading
import time
from datetime import date
from pathlib import Path

if __package__:
    from .dataroot import CURRENCIES
else:
    from dataroot import CURRENCIES

# Installed servers ship only src, so these shared rules are repeated here. A test keeps them equal to docs/alignment.
IDS = r"[A-Z]{2,4}-[0-9]{4,9}"
COMMON = ("id", "status", "updated_at", "updated_by")
FIELDS = {
    "vendor": ("name", "terms_days"),
    "purchase_order": ("vendor", "requisition", "author", "approvers", "due_date", "lines"),
    "demand_signal": ("kind", "item", "qty", "due_date"),
    "shipment": ("kind", "customer", "vendor", "ship_to", "shipped_date", "carrier", "tracking", "lines"),
    "arrival": ("kind", "purchase_order", "shipment", "arrived_date", "carrier", "tracking", "lines"),
}
LINE = ("line", "item", "qty", "price", "currency", "mr", "received_qty")
SHIPPED = ("line", "demand_signal", "item", "qty", "stock_module")
ARRIVED = ("line", "po_line", "item", "qty", "damaged_qty", "lot", "serials")
STATUSES = {
    "vendor": ("pending_approval", "active", "on_hold", "inactive"),
    "purchase_order": ("draft", "pending_approval", "issued", "in_transit", "partially_received", "received",
                       "closed_short", "rejected", "cancelled"),
    "demand_signal": ("draft", "confirmed", "fulfilled", "cancelled"),
    "shipment": ("draft", "packed", "shipped", "delivered", "cancelled"),
    "arrival": ("recorded", "cancelled"),
}
# What Ledger reads from each app.
SOURCES = {
    "purchasing": ("Purchasing Manager", ("vendor", "purchase_order")),
    "desk": ("Production Demand Desk", ("demand_signal",)),
    "shipping": ("Shipping & Receiving", ("shipment", "arrival")),
}
UNLISTED_SECONDS = 600  # A file is listed moments after it is written, so only an old one is a problem.


class Refused(ValueError):
    pass


def need(ok, reason):
    if not ok:
        raise Refused(reason)


def whole(value):
    return type(value) is int and 0 <= value < 2**53


def text(value, limit=500):
    return isinstance(value, str) and 0 < len(value) <= limit


def check(kind, record):
    """Refuse a record this version of Ledger could misread."""
    need(all(name in record for name in COMMON + FIELDS[kind]), "a required field is missing")
    need(record["status"] in STATUSES[kind], "its status is not one of the shared ones")
    if kind == "vendor":
        need(text(record["name"]), "the vendor has no name")
        need(record["terms_days"] is None or whole(record["terms_days"]), "the payment terms are not a number of days")
        return
    if kind == "demand_signal":
        need(record.get("price") is None or whole(record["price"]) and record.get("currency") in CURRENCIES, "its price is not valid")
        return
    if kind == "shipment":
        check_shipment(record)
        return
    if kind == "arrival":
        check_arrival(record)
        return
    need(isinstance(record["vendor"], str) and re.fullmatch(IDS, record["vendor"], re.ASCII), "the vendor's number is not valid")
    lines = record["lines"]
    need(isinstance(lines, list) and lines, "it has no lines")
    for line in lines:
        need(isinstance(line, dict) and all(name in line for name in LINE), "a line is missing a field")
        need(all(whole(line[name]) for name in ("line", "qty", "price", "received_qty")),
             "a quantity or price is not a whole number")
        need(line["currency"] in CURRENCIES, "an amount is not in " + " or ".join(CURRENCIES))
    need(len({line["line"] for line in lines}) == len(lines), "two lines have the same number")


def day(value):
    try:
        return isinstance(value, str) and bool(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value, re.ASCII)) and bool(date.fromisoformat(value))
    except ValueError:
        return False


def check_shipment(record):
    def number(value):
        return value is None or isinstance(value, str) and re.fullmatch(IDS, value, re.ASCII)

    need(number(record["customer"]), "the customer's number is not valid")
    need(record["shipped_date"] is None and record["status"] not in ("shipped", "delivered") or day(record["shipped_date"]), "the date it left is not valid")
    need(all(record[name] is None or text(record[name]) for name in ("ship_to", "carrier", "tracking")),
         "its address, carrier or tracking number is not valid")
    lines = record["lines"]
    need(isinstance(lines, list) and lines, "it has no lines")
    for line in lines:
        need(isinstance(line, dict) and all(name in line for name in SHIPPED), "a line is missing a field")
        need(whole(line["line"]) and whole(line["qty"]) and line["qty"], "a quantity is not a whole number")
        need(text(line["item"]) and number(line["demand_signal"]), "a line has no valid number")
        need(line.get("description") is None or text(line["description"]), "a description is not valid")
    need(len({line["line"] for line in lines}) == len(lines), "two lines have the same number")


def check_arrival(record):
    lines = record["lines"]
    need(isinstance(lines, list) and lines, "it has no lines")
    need(record["kind"] != "customer_return" or isinstance(record["shipment"], str) and re.fullmatch(IDS, record["shipment"], re.ASCII),
         "a return doesn't name its shipment")
    for line in lines:
        need(isinstance(line, dict) and all(name in line for name in ARRIVED), "a line is missing a field")
        need(whole(line["po_line"]) and whole(line["qty"]) and line["qty"], "a quantity is not a whole number")
    need(len({line["po_line"] for line in lines}) == len(lines), "two lines are for the same line")


class Outbox:
    """The newest version of each record one app shares, with anything that could not be read."""

    def __init__(self, folder, site, module="purchasing"):
        self.folder, self.site, self.module = Path(folder), site, module
        self.app, self.kinds = SOURCES[module]
        self.name = re.compile(module + r"\.([a-z]+(?:_[a-z]+)*)\.([0-9]{6})\.jsonl")
        self.guard, self.seen = threading.Lock(), {}

    def read(self):
        with self.guard:
            return self.load()

    def load(self):
        records, problems = {kind: {} for kind in self.kinds}, []
        try:
            listed = self.manifest()
        except FileNotFoundError:
            return dict(records=records, problems=[f"{self.app} hasn't shared any files yet."])
        except (OSError, ValueError, RecursionError) as error:
            reason = error if isinstance(error, Refused) else "it could not be read"
            return dict(records=records, problems=[f"manifest.json was refused: {reason}."])
        expected, stopped = {}, set()
        for name, kind, number, entry in listed:
            expected[kind] = expected.get(kind, 0) + 1
            if kind not in self.kinds or kind in stopped:
                continue
            try:
                need(number == expected[kind], f"file {expected[kind]:06d} is missing before it")
                for key, rev, record in self.file(name, kind, entry):
                    held = records[kind].get(key)
                    if held is None or rev > held[0]:
                        records[kind][key] = rev, record
            except (OSError, ValueError, RecursionError) as error:
                reason = error if isinstance(error, Refused) else "it could not be read"
                problems.append(f"{name} was refused: {reason}. Later changes of that kind are not shown.")
                stopped.add(kind)
        names = {name for name, *_ in listed}
        try:
            for path in self.folder.iterdir():
                if path.name.endswith(".jsonl") and path.name not in names and time.time() - path.stat().st_mtime > UNLISTED_SECONDS:
                    problems.append(f"{path.name[:80]} was ignored because manifest.json doesn't list it.")
        except OSError:
            pass
        self.seen = {name: value for name, value in self.seen.items() if name in names}
        return dict(records={kind: {key: record for key, (_, record) in found.items()} for kind, found in records.items()},
                    problems=problems)

    def manifest(self):
        data = json.loads((self.folder / "manifest.json").read_text(encoding="utf-8"))
        need(isinstance(data, dict) and isinstance(data.get("files"), list), "it is not a list of files")
        need(data.get("module") == self.module, "it belongs to another module")
        need(data.get("site") == self.site, "it belongs to another site")
        # A later 0.2.x only adds. Anything else could mean something different.
        need(isinstance(data.get("spec"), str) and re.fullmatch(r"0\.2\.\d+", data["spec"], re.ASCII), "this version of Ledger can't read its format")
        listed = []
        for entry in data["files"]:
            name = entry.get("name") if isinstance(entry, dict) else None
            match = self.name.fullmatch(name) if isinstance(name, str) else None
            need(match and whole(entry.get("bytes")) and isinstance(entry.get("sha256"), str), "an entry is not valid")
            listed.append((name, match[1], int(match[2]), entry))
        return sorted(listed, key=lambda item: item[1:3])

    def file(self, name, kind, entry):
        path = self.folder / name
        try:
            stat = path.stat()
        except FileNotFoundError:
            raise Refused("it is missing") from None
        # The manifest can change even when the batch on disk hasn't.
        need(whole(entry.get("records")), "its record count is not valid")
        mark = entry["sha256"], entry["bytes"], entry["records"], stat.st_size, stat.st_mtime_ns
        if name in self.seen and self.seen[name][0] == mark:
            return self.seen[name][1]
        content = path.read_bytes()
        need(len(content) == entry["bytes"] and hashlib.sha256(content).hexdigest() == entry["sha256"], "its contents changed after it was written")
        rows = []
        for row in content.decode("utf-8").removesuffix("\n").split("\n"):
            line = json.loads(row)
            need(isinstance(line, dict), "a line is not a record")
            need((line.get("site"), line.get("module"), line.get("type")) == (self.site, self.module, kind), "a line belongs somewhere else")
            key, rev, record = line.get("id"), line.get("rev"), line.get("record")
            need(isinstance(key, str) and re.fullmatch(IDS, key, re.ASCII) and whole(rev) and isinstance(record, dict) and record.get("id") == key,
                 "a line has no valid number")
            try:
                check(kind, record)
            except Refused as error:
                raise Refused(f"{key}: {error}") from None
            rows.append((key, rev, record))
        need(len(rows) == entry["records"], "it holds a different number of records than listed")
        self.seen[name] = mark, rows
        return rows
