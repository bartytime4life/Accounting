"""Turn bank transactions that aren't in the journal yet into entries, many at a time.

Each one goes to the account a person chose, or pays an invoice or bill, and is matched to its bank transaction.
"""
import re

if __package__:
    from . import billing
else:
    import billing

# Money in or out of these has to name an invoice or bill, or the balances no longer agree with the documents.
TRACKED = ("1100", "2000", "3900")


# Words banks add that don't say who a transaction is with.
PLAIN = set("""a ach and atm auto bank bill card cash check checkcard co credit crd date debit deposit des direct eft electronic for from id
    inc indn llc mobile of online on orig payment pending pmt point pos ppd purchase recurring ref sale the to transaction transfer trn
    visa web wire withdrawal""".split())


def key(memo):
    """Who a transaction is with, or nothing if it doesn't say. Store numbers, dates and card numbers change every time."""
    words = re.split(r"[^\w&]+", memo.casefold().replace("'", ""))
    return " ".join(w for w in words if len(w) > 1 and w not in PLAIN and not re.search(r"\d", w))


def short(who):
    """The first two words, for when only the city or branch differs."""
    return " ".join(who.split()[:2])


def learned(db):
    """The account last used for each kind of bank transaction, by direction."""
    known = {}
    for r in db.execute("""SELECT b.memo, b.cents, l.code FROM bank_rows b JOIN statements s ON s.id=b.statement
            JOIN lines l ON l.entry=b.entry AND l.code!=s.code
            WHERE (SELECT count(*) FROM lines WHERE entry=b.entry)=2 AND b.id NOT IN (SELECT row FROM bank_extra)
            ORDER BY b.day, b.id"""):
        who = key(r["memo"])
        if who and r["code"] not in TRACKED:
            for name in (who, short(who)):
                known[name, r["cents"] > 0] = r["code"]
    return known


def unpaid(db, document=None):
    return [dict(r) for r in db.execute(f"""SELECT d.id, d.kind, d.number, c.name, j.day, d.total-{billing.PAID}-{billing.CREDITED} balance
        FROM documents d JOIN journal j ON j.id=d.id JOIN contacts c ON c.id=d.contact WHERE d.void_entry IS NULL
        AND (?1 IS NULL OR d.id=?1) ORDER BY d.due, d.id""", (document,))]


def waiting(db, account, state):
    """Each unmatched bank transaction, with a suggestion when there's a good reason for one."""
    known, taken = learned(db), set()
    cash, card = account in billing.accounts_and_cash(db)[1], account in billing.cards(db)
    # Customers pay into a cash account. Bills can also be paid by card.
    docs = [d for d in unpaid(db) if d["balance"] > 0 and (cash or card and d["kind"] == "bill")]
    posted = {l["cents"] for l in state["ledger"] if not l["matched"] and not l["opening"]}
    rows = []
    for r in state["rows"]:
        if r["entry"] is not None:
            continue
        cents = int(r["cents"])
        fits = [d for d in docs if (d["kind"] == "invoice") == (cents > 0) and d["day"] <= r["day"] and d["balance"] >= abs(cents)]
        fits.sort(key=lambda d: d["balance"] != abs(cents))
        exact = [d["id"] for d in fits if d["balance"] == abs(cents) and d["id"] not in taken]
        code = document = None
        if r["cents"] not in posted:  # Otherwise it may be recorded already, so leave it to the person.
            who = key(r["memo"])
            code = known.get((who, cents > 0)) or known.get((short(who), cents > 0))
            code = None if code == account else code
            if not code and len(exact) == 1:
                document = exact[0]
                taken.add(document)
        rows.append(dict(id=r["id"], day=r["day"], memo=r["memo"], cents=r["cents"], who=short(key(r["memo"])), posted=r["cents"] in posted, code=code, document=document,
                         documents=[dict(id=d["id"], number=d["number"], party=d["name"], balance=str(d["balance"])) for d in fits[:40]]))
    return rows


def save(db, account, state, data, field, amount, post):
    """Post and match every chosen transaction, or none of them."""
    items, token = data.get("items"), field(data, "request_id", 64)
    if not isinstance(items, list) or not 1 <= len(items) <= 500:
        raise ValueError("Choose 1–500 bank transactions.")
    rows, done = {r["id"]: r for r in state["rows"]}, set()
    for item in items:
        row = rows.get(item.get("row")) if isinstance(item, dict) and type(item.get("row")) is int else None
        if not row or row["entry"] is not None or row["id"] in done:
            raise ValueError("One of these is already matched. Refresh and check.")
        done.add(row["id"])
        cents, mark = int(row["cents"]), f"{token}-{row['id']}"
        try:
            if item.get("document") is not None:
                want = "invoice" if cents > 0 else "bill"
                chosen = item["document"]
                doc = next(iter(unpaid(db, chosen)), None) if type(chosen) is int and 0 < chosen < 2**63 else None
                if not doc or doc["kind"] != want:
                    raise ValueError(f"Choose an unpaid {want}.")
                value = f"{abs(cents) // 100}.{abs(cents) % 100:02}"
                billing.save(db, "/payments", dict(document=doc["id"], code=account, date=row["day"], amount=value, request_id=mark),
                             field, amount, post)
                entry = db.execute("SELECT id FROM journal WHERE request_id=?", (mark,)).fetchone()[0]
            else:
                code = field(item, "code", 8)
                if code == account or code in TRACKED or not db.execute("SELECT 1 FROM accounts WHERE code=?", (code,)).fetchone():
                    raise ValueError("Choose another account.")
                entry = post(db, row["day"], row["memo"][:200].strip(), mark, {account: cents, code: -cents})
        except ValueError as error:
            raise ValueError(f"{row['day']} · {row['memo'][:60]}: {error}") from error
        db.execute("UPDATE bank_rows SET entry=? WHERE id=?", (entry, row["id"]))
