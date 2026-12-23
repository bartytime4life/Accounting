"""Bring accounts, contacts, balances and unpaid documents in from other accounting software.

A snapshot is what the other system said on one day. It comes from CSV files here or from a
connection (see connections.py). prepare() suggests where everything belongs without changing
anything. apply() adds the accounts and contacts the person agreed to. The balances and unpaid
documents then go through the opening balances screen, which checks and posts them.

snapshot = {source, date, accounts: [{code, name, kind, role, cents}], contacts: [{kind, name, email, phone}],
            documents: [{kind, number, party, issued, due, cents}], notes: [text]}
role is receivable, payable, cash or None. cents is positive for a debit.
"""
import csv
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import StringIO

if __package__:
    from . import opening
else:
    import opening

TYPES = ("Asset", "Liability", "Equity", "Revenue", "Expense")
CONTROL = {"receivable": "1100", "payable": "2000"}
RESERVED = {"1000", "1010", "1100", "2000", "2200", "3900"}
FREE = {"Asset": (1600, 2000), "Liability": (2700, 3000), "Equity": (3300, 3900), "Revenue": (4500, 5000), "Expense": (7000, 10000)}
MOST = {"accounts": 1000, "contacts": 5000, "documents": opening.LIMIT}
KIND_WORDS = [
    ("Liability", r"payable|credit card|loan|mortgage|accrued|deferred revenue|unearned|liabilit"),
    ("Equity", r"equity|capital|retained|draw|dividend|net assets|common stock|contribution"),
    ("Asset", r"asset|bank|cash|checking|chequing|savings|receivable|inventory|prepaid|undeposited|equipment|accumulated|deposits? paid"),
    ("Expense", r"expense|cost of|cogs|wages|rent|insurance|utilities|fees|supplies|advertising|depreciation|payroll|meals|travel"),
    ("Revenue", r"income|revenue|sales|turnover")]


def cents(value):
    """Whole cents from another system's amount: 1,234.50, $5, (12.00), -3 or a number."""
    text = str(value if value is not None else "").strip().replace("\u2212", "-")
    negative = text.startswith("(") and text.endswith(")")
    text = re.sub(r"[$,\s]|USD", "", text.strip("()"))
    if text in ("", "-"):
        return 0
    try:
        number = Decimal(text)
        if not number.is_finite() or abs(number) >= 10**10:
            raise InvalidOperation
    except InvalidOperation:
        raise ValueError(f"“{str(value)[:30]}” is not an amount.") from None
    result = int((number * 100).to_integral_value(rounding="ROUND_HALF_UP"))
    return -result if negative else result


def clean(value, limit):
    return " ".join(str(value or "").split())[:limit].strip()


def role_of(name, kind=None):
    """Spot the receivables and payables accounts by name when the other system doesn't say."""
    if kind in (None, "Asset") and re.search(r"accounts?\s*receivable|trade debtors|\bA/R\b", name, re.I):
        return "receivable"
    if kind in (None, "Liability") and re.search(r"accounts?\s*payable|trade creditors|\bA/P\b", name, re.I):
        return "payable"
    return None


# Review

def prepare(db, snapshot):
    """Suggest where each account goes, and list what is new. Changes nothing."""
    day, notes = snapshot["date"], list(snapshot.get("notes", ()))
    existing = {r["name"].casefold(): dict(r) for r in db.execute("SELECT code,name,kind FROM accounts")}
    used, names = RESERVED | {a["code"] for a in existing.values()}, set(existing)
    # Numbers the other system uses are set aside, so an invented one never takes them.
    wanted = {clean(a.get("code"), 20) for a in snapshot["accounts"]}
    accounts, totals = [], {"receivable": 0, "payable": 0}
    for source in sorted(snapshot["accounts"], key=lambda a: (clean(a.get("code"), 20), a["name"])):
        name, code, kind, role = clean(source["name"], 80), clean(source.get("code"), 20), source.get("kind"), source.get("role")
        if not name:
            continue
        match = existing.get(name.casefold())
        if role in CONTROL:
            totals[role] += source["cents"]
            target = CONTROL[role]
        elif match and (match["kind"] == kind or not kind) and match["code"] not in (*CONTROL.values(), opening.CLEARING):
            target, kind = match["code"], match["kind"]
        elif (again := existing.get(f"{name[:60]} · {kind}".casefold())) and again["kind"] == kind:
            target = again["code"]
        else:
            target = None
            if name.casefold() in names:
                name = distinct(f"{name[:60]} · {kind or 'Imported'}", names)
            names.add(name.casefold())
            if not re.fullmatch("[0-9]{3,8}", code) or code in used:
                code = next_code(kind, used | wanted)
            used.add(code)
        accounts.append(dict(name=name, code=code, kind=kind, role=role, cents=source["cents"], target=target))

    documents, seen = [], set()

    def unused(kind, party, number):
        # Ledger needs invoice numbers to be unique overall, and bill numbers for each vendor.
        group, label, n = None if kind == "invoice" else party.casefold(), number, 1
        while (kind, group, label.casefold()) in seen:
            n += 1
            label = f"{number[:33]} ({n})"
        seen.add((kind, group, label.casefold()))
        return label

    for source in snapshot["documents"]:
        kind, party = source["kind"], clean(source["party"], 100) or "Name not given"
        if source["cents"] <= 0 or source["issued"] > day:
            continue
        number = unused(kind, party, clean(source["number"], 36) or "No number")
        documents.append(dict(kind=kind, number=number, party=party, issued=source["issued"],
                              due=max(source["due"] or source["issued"], source["issued"]), cents=source["cents"]))
    listed = {k: sum(d["cents"] for d in documents if d["kind"] == k) for k in ("invoice", "bill")}
    # Whatever the unpaid documents don't explain still has to be carried forward.
    if snapshot["accounts"]:
        for kind, role, sign, who, credit in (("invoice", "receivable", 1, "Customers", ("Customer credits", "Liability")),
                                              ("bill", "payable", -1, "Vendors", ("Vendor credits", "Asset"))):
            rest = totals[role] * sign - listed[kind]
            word = "receivable" if kind == "invoice" else "payable"
            if rest > 0:
                party = f"{who} not listed separately"
                documents.append(dict(kind=kind, number=unused(kind, party, "OPENING"), party=party, issued=day, due=day, cents=rest))
                notes.append(f"{opening.dollars(rest)} of accounts {word} isn't on the unpaid {kind}s found, so it's added as one extra {kind}.")
            elif rest < 0:
                name, group = credit
                match = next((a for a in accounts if a["name"].casefold() == name.casefold() and a["kind"] == group), None)
                known = existing.get(name.casefold())
                if match:
                    match["cents"] += rest * sign
                elif known and known["kind"] == group:
                    accounts.append(dict(name=name, code=known["code"], kind=group, role=None, cents=rest * sign, target=known["code"]))
                else:
                    accounts.append(dict(name=distinct(name, names), code=next_code(group, used | wanted), kind=group,
                                         role=None, cents=rest * sign, target=None))
                notes.append(f"The unpaid {kind}s come to {opening.dollars(rest)} more than accounts {word}. This is usually credits or "
                             f"payments not yet applied, so the difference goes to {name}.")
    difference = sum(a["cents"] for a in accounts if a["role"] not in CONTROL) + sum(
        d["cents"] * (1 if d["kind"] == "invoice" else -1) for d in documents)
    if snapshot["accounts"] and difference:
        notes.append(f"The balances are {opening.dollars(difference)} out. Check that nothing is missing before you post them.")
    if len(documents) > MOST["documents"]:
        raise ValueError(f"There are {len(documents):,} unpaid invoices and bills. Ledger can bring in up to {MOST['documents']:,}.")

    have = {(r["kind"], r["name"].casefold()) for r in db.execute("SELECT kind,name FROM contacts")}
    contacts, known = [], 0
    for source in snapshot["contacts"]:
        name, email = clean(source["name"], 100), clean(source.get("email"), 254)
        key = (source["kind"], name.casefold())
        if not name:
            continue
        if key in have:
            known += 1
            continue
        have.add(key)
        contacts.append(dict(kind=source["kind"], name=name, email=email if "@" in email else "", phone=clean(source.get("phone"), 40)))
    for key, items in (("accounts", accounts), ("contacts", contacts)):
        if len(items) > MOST[key]:
            raise ValueError(f"There are {len(items):,} {key}. Ledger can bring in up to {MOST[key]:,} at a time.")
    return dict(source=snapshot["source"], date=day, accounts=accounts, documents=documents, contacts=contacts,
                known=known, notes=notes, opened=opening.status(db) is not None)


def distinct(name, names):
    result, n = name, 1
    while result.casefold() in names:
        n += 1
        result = f"{name[:74]} ({n})"
    names.add(result.casefold())
    return result


def next_code(kind, used):
    first, last = FREE.get(kind, (90000, 99999))
    for code in (*range(first, last, 10), *range(first * 100, last * 100)):
        if str(code) not in used:
            used.add(str(code))
            return str(code)
    raise ValueError("There are no free account numbers left.")


def apply(db, obj, field):
    """Add the accounts and contacts the person reviewed. Contacts already saved are left alone."""
    accounts, contacts = obj.get("accounts"), obj.get("contacts")
    if not isinstance(accounts, list) or not isinstance(contacts, list) or len(accounts) > MOST["accounts"] or len(contacts) > MOST["contacts"]:
        raise ValueError("Review the accounts and contacts again.")
    codes, names = set(), set()
    for row in db.execute("SELECT code,name FROM accounts"):
        codes.add(row["code"])
        names.add(row["name"].casefold())
    for a in accounts:
        code, name, kind = field(a, "code", 8), field(a, "name", 80), a.get("kind")
        if not re.fullmatch("[0-9]{3,8}", code) or kind not in TYPES:
            raise ValueError(f"Choose a type and a 3–8 digit number for {name}.")
        if code in codes or code == opening.CLEARING:
            raise ValueError(f"Account number {code} is already used. Choose another for {name}.")
        if name.casefold() in names:
            raise ValueError(f"An account named {name} already exists. Choose it from the list instead.")
        codes.add(code)
        names.add(name.casefold())
        db.execute("INSERT INTO accounts VALUES(?,?,?)", (code, name, kind))
        if a.get("role") == "cash" and kind == "Asset":
            db.execute("INSERT INTO flow_roles VALUES(?,'Cash')", (code,))
    for c in contacts:
        kind, name = c.get("kind") if isinstance(c, dict) else None, " ".join(field(c, "name", 100).split())
        email, phone = c.get("email", ""), c.get("phone", "")
        if kind not in ("customer", "vendor") or not isinstance(email, str) or not isinstance(phone, str) or len(email) > 254 or len(phone) > 40:
            raise ValueError(f"Check the details for {name}.")
        db.execute("INSERT INTO contacts(kind,name,email,phone) VALUES(?,?,?,?) ON CONFLICT(kind,name) DO NOTHING", (kind, name, email, phone))


# Files

def key(text):
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


def table(raw, label, *required):
    """Rows under the first line that has the needed columns. Reports often start with a title."""
    if not isinstance(raw, str) or "\x00" in raw:
        raise ValueError(f"The {label} file isn't a CSV file. In Excel, use Save As and choose CSV.")
    try:
        lines = [[c.strip() for c in row] for row in csv.reader(StringIO(raw.lstrip("\ufeff"), newline=""))]
    except csv.Error:
        raise ValueError(f"The {label} file couldn't be read as CSV.") from None
    for i, row in enumerate(lines[:30]):
        heads = [key(c) for c in row]
        if all(any(alias in heads for alias in aliases) for aliases in required):
            width = len(heads)
            return heads, [(r + [""] * width)[:max(width, len(r))] for r in lines[i + 1:] if any(r)]
    needed = ", ".join(aliases[0] for aliases in required)
    raise ValueError(f"The {label} file needs these column headings: {needed}.")


def pick(heads, *aliases):
    return next((heads.index(a) for a in aliases if a in heads), None)


def cell(row, index):
    return row[index] if index is not None else ""


def day_of(value, order):
    text = value.strip().split("T")[0]
    for style in ("%Y-%m-%d", *(("%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y") if order == "DMY" else ("%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y")),
                  "%d %b %Y", "%b %d, %Y", "%d %B %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(text, style).date().isoformat()
        except ValueError:
            pass
    raise ValueError(f"“{text[:30]}” is not a date in the format you chose.")


def kind_of(text):
    """Ledger's account type from another system's type or account name."""
    text = str(text).replace("_", " ")
    return next((kind for kind, words in KIND_WORDS if re.search(words, text, re.I)), None)


BALANCES = ("balance", "closing balance", "ending balance", "amount", "net")
OWED = ("open balance", "amount due", "balance due", "outstanding", "outstanding amount", "amount outstanding", "unpaid amount", "unpaid", "remaining amount", "due amount", "balance")


def read_accounts(raw):
    heads, rows = None, None
    for need in ((("debit", "debits", "ytd debit"), ("credit", "credits", "ytd credit")), (BALANCES,)):
        try:
            heads, rows = table(raw, "trial balance", *need)
            break
        except ValueError as error:
            problem = error
    if heads is None:
        if "column headings" in str(problem):
            raise ValueError("The trial balance file needs Debit and Credit columns, or a Balance column.")
        raise problem
    debit, credit = pick(heads, "ytd debit", "debit", "debits"), pick(heads, "ytd credit", "credit", "credits")
    balance = pick(heads, *BALANCES) if debit is None or credit is None else None
    code_at = pick(heads, "account code", "account number", "account no", "acct no", "code", "number", "nominal code")
    type_at = pick(heads, "account type", "type", "category", "classification")
    name_at = pick(heads, "account name", "account", "name", "ledger account", "description")
    if name_at is None:
        name_at = next(i for i in range(len(heads) + 1) if i not in (debit, credit, balance, code_at, type_at))
    accounts = []
    for row in rows:
        name, code = cell(row, name_at) if name_at < len(row) else "", cell(row, code_at)
        if not name or re.match(r"(grand |net )?totals?\b", name, re.I):
            continue
        amounts = [cell(row, i) for i in ((balance,) if balance is not None else (debit, credit))]
        if not any(re.search(r"\d", a) for a in amounts):
            continue
        value = cents(amounts[0]) - (cents(amounts[1]) if balance is None else 0)
        if not code:
            lead, tail = re.match(r"(\d{3,8})\s*[·:.-]?\s+(\D.*)$", name), re.match(r"(.*\S)\s*\((\d{1,8})\)$", name)
            if lead:
                code, name = lead[1], lead[2]
            elif tail:
                name, code = tail[1], tail[2]
        kind = kind_of(cell(row, type_at)) or kind_of(name)
        role = role_of(name) or role_of(cell(row, type_at))
        if not role and kind == "Asset" and re.search(r"\b(bank|cash|checking|chequing|savings)\b", f"{name} {cell(row, type_at)}", re.I):
            role = "cash"
        accounts.append(dict(code=code, name=name, kind=kind, role=role, cents=value))
    if not accounts:
        raise ValueError("The trial balance file has no accounts with balances.")
    return accounts


def read_unpaid(raw, kind, order):
    label = f"unpaid {kind}s"
    dates = ("date", "invoice date", "bill date", "issue date", "issued", "transaction date", "txn date")
    heads, rows = table(raw, label, dates, OWED)
    issued, due, owed = pick(heads, "invoice date", "bill date", "issue date", "issued", *dates), pick(heads, "due date", "due"), pick(heads, *OWED)
    party = pick(heads, *(("customer", "customer name", "client", "client name") if kind == "invoice" else ("vendor", "vendor name", "supplier", "supplier name")),
                 "contact", "contact name", "name", "display name", "company")
    number = pick(heads, *(("invoice number", "invoice no", "invoice") if kind == "invoice" else ("bill number", "bill no", "bill", "invoice number")),
                  "number", "num", "no", "document number", "reference", "ref")
    kind_at = pick(heads, "transaction type", "type")
    result, group = [], ""
    for i, row in enumerate(rows):
        text = next(c for c in row if c)
        if re.match(r"(grand )?totals?\b", text, re.I):
            continue
        if not cell(row, owed):
            # Some reports put the customer or vendor on its own line above their documents.
            group = text if sum(map(bool, row)) == 1 else group
            continue
        if re.search(r"payment|credit|journal|deposit", cell(row, kind_at), re.I):
            continue
        try:
            value = cents(cell(row, owed))
            when = day_of(cell(row, issued), order)
            until = day_of(cell(row, due), order) if cell(row, due) else None
        except ValueError as error:
            raise ValueError(f"{label.capitalize()} file, row {i + 1} under the headings: {error}") from None
        result.append(dict(kind=kind, number=cell(row, number), party=cell(row, party) or group, issued=when, due=until, cents=value))
    return result


def read_contacts(raw, kind):
    names = ("name", "customer", "vendor", "customer name", "vendor name", "supplier", "display name", "company name", "company", "contact name", "client", "full name", "organization")
    heads, rows = table(raw, f"{kind}s", names)
    name = pick(heads, "display name", "customer name", "vendor name", "customer", "vendor", "supplier", "company name", "company", "organization", "contact name", "client", "name", "full name")
    email, phone = pick(heads, "email", "email address", "emailaddress", "main email", "e mail"), pick(heads, "phone", "phone number", "phone numbers", "main phone", "telephone", "mobile", "work phone")
    return [dict(kind=kind, name=cell(r, name), email=cell(r, email).split(",")[0], phone=cell(r, phone)) for r in rows
            if cell(r, name) and not re.match(r"totals?$", cell(r, name), re.I)]


def from_files(obj, field):
    files, order, day = obj.get("files"), obj.get("order"), field(obj, "date", 10)
    if order not in ("MDY", "DMY") or not isinstance(files, dict):
        raise ValueError("Choose the files and the date order.")
    if date.fromisoformat(day).isoformat() != day or day > date.today().isoformat():
        raise ValueError("Choose a date that isn't in the future.")
    snapshot = dict(source="your files", date=day, accounts=[], contacts=[], documents=[], notes=[])
    if files.get("accounts"):
        snapshot["accounts"] = read_accounts(files["accounts"])
    for kind in ("invoice", "bill"):
        if files.get(kind + "s"):
            found = read_unpaid(files[kind + "s"], kind, order)
            later = sum(d["issued"] > day for d in found)
            if later:
                snapshot["notes"].append(f"{later} {kind}{'s' if later > 1 else ''} dated after {day} left out.")
            snapshot["documents"] += found
    for kind in ("customer", "vendor"):
        if files.get(kind + "s"):
            snapshot["contacts"] += read_contacts(files[kind + "s"], kind)
    if not (snapshot["accounts"] or snapshot["contacts"] or snapshot["documents"]):
        raise ValueError("Choose at least one file.")
    return snapshot
