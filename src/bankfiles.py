"""Read the files banks offer for download: CSV in its many layouts, and OFX, QFX and QBO."""
import csv
import html
import re
from datetime import datetime
from io import StringIO

DATES = ("posting date", "posted date", "post date", "date posted", "date", "transaction date", "trans date", "trans. date", "effective date")
MEMOS = ("description", "transaction description", "original description", "statement description", "memo", "payee", "details", "name", "transaction")
AMOUNTS = ("amount", "transaction amount", "signed amount", "amount (usd)", "amount usd")
DEBITS = ("debit", "debits", "withdrawal", "withdrawals", "money out", "debit amount", "amount debit", "withdrawal amount", "withdrawals (-)", "paid out")
CREDITS = ("credit", "credits", "deposit", "deposits", "money in", "credit amount", "amount credit", "deposit amount", "deposits (+)", "paid in")
REFS = ("transaction id", "fitid", "transaction_id")
SIGNS = {"debit": -1, "dr": -1, "credit": 1, "cr": 1}


def cents(raw):
    if not isinstance(raw, str):
        raise ValueError("Enter an amount.")
    value = re.sub(r"\s|usd$", "", raw.strip().replace("\u2212", "-"), flags=re.I)
    if value.startswith("(") and value.endswith(")"):
        value = "-" + value[1:-1]
    if not re.fullmatch(r"(?:[+-]?\$?|\$[+-])(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)?(?:\.[0-9]{1,2})?", value) or not re.search("[0-9]", value):
        raise ValueError("Use a USD amount with at most two decimal places.")
    whole, _, part = value.replace(",", "").replace("$", "").lstrip("+-").partition(".")
    if len(whole) > 14:
        raise ValueError("Amount is too large.")
    return (-1 if "-" in value else 1) * (100 * int(whole or 0) + int(part.ljust(2, "0")))


def day(raw, order="MDY"):
    if isinstance(raw, str):
        text = re.sub(r"[ T]\d{1,2}:\d{2}.*$", "", raw.strip())  # Some files add a time.
        slash = ("%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y") if order == "MDY" else ("%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y")
        for fmt in ("%Y-%m-%d", *slash, "%Y/%m/%d", "%b %d, %Y", "%d %b %Y", "%d-%b-%Y"):
            try:
                return datetime.strptime(text, fmt).date().isoformat()
            except ValueError:
                pass
    raise ValueError("Invalid date. Check the selected date format.")


def works(read, *values):
    try:
        read(*values)
        return True
    except ValueError:
        return False


def columns(names):
    """Where each thing is, or None if this row isn't a header."""
    names = [n.strip().lower() for n in names]

    def find(aliases):
        name = next((a for a in aliases if a in names), None)
        if name and names.count(name) > 1:
            raise ValueError("Provide a CSV header with distinct column names.")
        return None if name is None else names.index(name)
    found = {key: find(aliases) for key, aliases in dict(date=DATES, memo=MEMOS, amount=AMOUNTS, debit=DEBITS, credit=CREDITS, ref=REFS).items()}
    pair = found["debit"] is not None and found["credit"] is not None
    if found["date"] is None or found["memo"] is None or not (pair or found["amount"] is not None):
        return None
    if found["amount"] is not None and (found["debit"] is not None or found["credit"] is not None):
        raise ValueError("Include only one amount format in the file.")
    return found


def guess(rows, order):
    """Columns for a file without a header: one that is always a date, one always an amount, and the wordiest of the rest."""
    width = min(len(cells) for _, cells in rows)
    every = {i: [cells[i] for _, cells in rows] for i in range(width)}
    dates = [i for i in every if all(works(day, v, order) for v in every[i])]
    money = [i for i in every if i not in dates and all(works(cents, v) for v in every[i])]
    words = {i: sum(len(re.findall("[^\\W\\d_]", v)) for v in every[i]) for i in every if i not in dates + money}
    if not dates or len(money) != 1 or not words or not max(words.values()):
        raise ValueError("Expected columns for Date, Description and either Amount or Debit and Credit.")
    return dict(date=dates[0], memo=max(words, key=words.get), amount=money[0], debit=None, credit=None, ref=None)


def table(raw, order):
    """The rows of a CSV as (line number, date, description, amount in cents, transaction ID), before any checks on them."""
    lines = raw.splitlines()[:40]
    comma = max(",;\t", key=lambda mark: max((line.count(mark) for line in lines), default=0))
    reader = csv.reader(StringIO(raw, newline=""), delimiter=comma, strict=True)
    rows = [(reader.line_num, cells) for cells in reader if any(c.strip() for c in cells)]
    if not rows:
        raise ValueError("The file is empty.")
    top = where = None
    for top, (_, names) in enumerate(rows[:30]):  # Some banks put a summary first.
        where = columns(names)
        if where:
            break
    if where:
        width, rows = len(names), rows[top + 1:]
    else:
        where, width = guess(rows, order), max(len(cells) for _, cells in rows)
    kept = []
    for number, cells in rows:
        if any(c.strip() for c in cells[width:]):
            raise ValueError(f"CSV line {number} — Column count differs from the header.")
        cells = [c.strip() for c in cells[:width]] + [""] * (width - len(cells))
        value = [cells[where[k]] for k in ("amount", "debit", "credit") if where[k] is not None]
        if not any(value) and re.search("(beginning|starting|opening|ending|closing) balance", cells[where["memo"]], re.I):
            continue
        kept.append((number, cells))
    # Without minus signs, a column that says debit or credit on every row gives the direction.
    signs = None
    if where["amount"] is not None and kept and not any(re.search(r"[-(\u2212]", cells[where["amount"]]) for _, cells in kept):
        signs = next((i for i in range(width) if i not in where.values() and all(cells[i].lower() in SIGNS for _, cells in kept)), None)
    # Some banks show withdrawals as negative in their own column.
    below = where["debit"] is not None and all(cells[where["debit"]][:1] in ("", "-", "(", "\u2212") or not works(cents, cells[where["debit"]])
                                                or not cents(cells[where["debit"]]) for _, cells in kept)
    for number, cells in kept:
        try:
            if where["amount"] is not None:
                value = cents(cells[where["amount"]])
                if signs is not None:
                    value *= SIGNS[cells[signs].lower()]
            else:
                out, into = (cents(cells[where[k]] or "0") for k in ("debit", "credit"))
                out = -out if below else out
                if min(out, into) < 0 or (out and into):
                    raise ValueError("Use one positive debit or credit.")
                value = into - out
            yield number, day(cells[where["date"]], order), cells[where["memo"]], value, cells[where["ref"]] if where["ref"] is not None else ""
        except ValueError as error:
            raise ValueError(f"CSV line {number} — {error}") from error


def ofx(raw):
    """The same from OFX, whose older form leaves out closing tags."""
    def tag(block, name):
        found = re.search(rf"<{name}>([^<\r\n]*)", block, re.I)
        return html.unescape(found[1]).strip() if found else ""
    if len({m.strip() for m in re.findall(r"<ACCTID>([^<\r\n]*)", raw, re.I)}) > 1:
        raise ValueError("This file covers several accounts. Download one account at a time.")
    if tag(raw, "CURDEF").upper() not in ("", "USD"):
        raise ValueError("This account isn't in US dollars.")
    for number, block in enumerate(re.split(r"<STMTTRN>", raw, flags=re.I)[1:], 1):
        block = re.split(r"</STMTTRN>|</BANKTRANLIST>", block, flags=re.I)[0]
        try:
            name, memo = tag(block, "NAME"), tag(block, "MEMO")
            posted = datetime.strptime(tag(block, "DTPOSTED")[:8], "%Y%m%d").date().isoformat()
            value = re.sub(r"(\.\d\d)0+$", r"\1", tag(block, "TRNAMT"))
            who = memo if memo.startswith(name) else name if name.startswith(memo) else f"{name} {memo}"
            yield number, posted, who, cents(value), tag(block, "FITID")
        except ValueError as error:
            raise ValueError(f"Transaction {number} in the file — {error}") from error


def face(rows, change):
    """Point card charges down and payments up. Card files do it either way, so use whichever fits the balances."""
    net = sum(int(r["cents"]) for r in rows)
    if net == change != -net:
        return
    if -net == change != net or sum(int(r["cents"]) > 0 for r in rows) * 2 > len(rows):  # Most card transactions are charges.
        for r in rows:
            r["cents"] = str(-int(r["cents"]))


def read(raw, order, start, end):
    """Transactions within the statement dates, and how many were left out for being outside them."""
    if not isinstance(raw, str) or order not in ("MDY", "DMY") or "\x00" in raw:
        raise ValueError("Choose a CSV, QFX, QBO or OFX file and a date format.")
    raw = raw.lstrip("\ufeff")
    is_ofx = re.search("<OFX>", raw[:5000], re.I)
    rows, seen, refs, outside = [], set(), set(), 0
    try:
        for number, posted, memo, value, ref in ofx(raw) if is_ofx else table(raw, order):
            if not start <= posted <= end:
                outside += 1
                continue
            place = f"Transaction {number} in the file" if is_ofx else f"CSV line {number}"
            if not memo or len(memo) > 500 or len(ref) > 200:
                raise ValueError(f"{place} — Check description (1–500 characters) and transaction ID (up to 200).")
            if ref and ref in refs:
                raise ValueError(f"{place} — Repeated transaction ID.")
            if not value:
                raise ValueError(f"{place} — Zero transaction amount.")
            refs.add(ref)
            identity = (posted, " ".join(memo.casefold().split()), value)
            rows.append(dict(day=posted, memo=memo, cents=str(value), ref=ref, duplicate=identity in seen))
            seen.add(identity)
    except csv.Error as error:
        raise ValueError(f"This file couldn't be read as a CSV: {error}.") from error
    if outside and not rows:
        raise ValueError("None of the transactions in this file are within the statement dates. Check the dates and the date format.")
    return rows, outside
