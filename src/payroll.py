"""Read the journal file that Payroll makes for a payday, so somebody can check it and post it."""
import csv
import hashlib
import io
import re

if __package__:
    from .billing import iso
else:
    from billing import iso

HEADER = ["Date", "Description", "Account code", "Account", "Line", "Debit", "Credit"]
OTHER = "This isn't a journal file for Ledger. In Payroll, open the approved payroll and choose Journal for Ledger."


def cents(text):
    if not text:
        return 0
    if not re.fullmatch(r"[0-9]{1,10}\.[0-9]{2}", text):
        raise ValueError("An amount in this file can't be read. Download it from Payroll again.")
    return int(text.replace(".", ""))


def dollars(value):
    return f"{value // 100}.{value % 100:02}"


def token(db, day, memo):
    """The same payroll always gets the same request ID, so the journal's unique request_id stops a second posting."""
    base = "payroll-" + hashlib.sha256(f"{day}\n{memo}".encode()).hexdigest()[:32]
    # A copy typed in by hand has another request ID, and is found by its date and description.
    earlier = db.execute("""SELECT id, request_id, id IN (SELECT entry FROM reversals) undone FROM journal
                            WHERE substr(request_id,1,?)=? OR (day=? AND memo=?) ORDER BY id""",
                         (len(base), base, day, memo)).fetchall()
    for entry in earlier:
        if not entry["undone"]:
            raise ValueError(f"This payroll is already in the journal as entry #{entry['id']}. To post it again, reverse that entry first.")
    used = sum(entry["request_id"].startswith(base) for entry in earlier)
    return f"{base}-{used + 1}" if used else base


def prepare(db, body, field):
    """Check the file against these books. Nothing is saved."""
    text = field(body, "file", 60000)
    rows = [row for row in csv.reader(io.StringIO(text.lstrip("\ufeff"), newline=""), strict=True) if row]
    if not rows or rows[0] != HEADER or len(rows) < 3 or any(len(row) != len(HEADER) for row in rows):
        raise ValueError(OTHER)
    if len({(row[0], row[1]) for row in rows[1:]}) != 1:
        raise ValueError("This file holds more than one payroll. Add them one at a time.")
    day, memo = rows[1][0], rows[1][1].strip()
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", day) or not 0 < len(memo) <= 200:
        raise ValueError(OTHER)
    totals, called = {}, {}
    for _, _, code, name, _, debit, credit in rows[1:]:
        debit, credit = cents(debit), cents(credit)
        if not re.fullmatch("[0-9]{3,8}", code) or bool(debit) == bool(credit):
            raise ValueError(OTHER)
        totals[code] = totals.get(code, 0) + debit - credit
        called.setdefault(code, name)
    if sum(totals.values()):
        raise ValueError("The debits and credits in this file don't match. Download it from Payroll again.")
    # Ledger keeps one line for each account in an entry.
    totals = {code: value for code, value in totals.items() if value}
    if len(totals) < 2:
        raise ValueError("Every line in this file uses the same account. Check the journal accounts in Payroll's settings.")
    known = {r["code"] for r in db.execute("SELECT code FROM accounts")}
    return dict(date=iso(day), description=memo, request_id=token(db, day, memo),
                lines=[dict(code=code, debit=dollars(value) if value > 0 else "", credit=dollars(-value) if value < 0 else "")
                       for code, value in totals.items()],
                missing=[dict(code=code, name=called[code][:80]) for code in totals if code not in known])
