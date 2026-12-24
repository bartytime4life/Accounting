import csv
import json
import re
import shutil
import sqlite3
from contextlib import closing
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

if __package__:
    from .central_backup import request_startup_backup
else:
    from central_backup import request_startup_backup

if __package__:
    from . import bank, billing, budgets, closed_books, contacts, estimating, importing, jobs, mailing, opening, payroll, purchasing, quantities, receipts, repeating, reversing, shipping, tax
else:
    import bank, billing, budgets, closed_books, contacts, estimating, importing, jobs, mailing, opening, payroll, purchasing, quantities, receipts, repeating, reversing, shipping, tax

ROOT = Path(__file__).resolve().parent
DB = ROOT.parent / "data" / "ledger.sqlite3"
TYPES = ["Asset", "Liability", "Equity", "Revenue", "Expense"]
STARTER = [
    ("1000", "Checking", "Asset"),
    ("1010", "Cash on hand", "Asset"),
    ("1100", "Accounts receivable", "Asset"),
    ("1500", "Equipment", "Asset"),
    ("2000", "Accounts payable", "Liability"),
    ("2100", "Credit card", "Liability"),
    ("3000", "Owner's capital", "Equity"),
    ("3100", "Owner's draws", "Equity"),
    ("4000", "Sales", "Revenue"),
    ("4100", "Service revenue", "Revenue"),
    ("5000", "Cost of goods sold", "Expense"),
    ("6000", "Rent", "Expense"),
    ("6100", "Office supplies", "Expense"),
    ("6200", "Utilities", "Expense"),
]


def connect(path=DB):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize(db, accounts=STARTER, roles=None):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS accounts(
            code TEXT PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE, kind TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS flow_roles(
            code TEXT PRIMARY KEY REFERENCES accounts(code), role TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS journal(
            id INTEGER PRIMARY KEY, day TEXT NOT NULL, memo TEXT NOT NULL,
            request_id TEXT UNIQUE NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS lines(
            entry INTEGER NOT NULL REFERENCES journal(id),
            code TEXT NOT NULL REFERENCES accounts(code),
            cents INTEGER NOT NULL CHECK(cents != 0),
            PRIMARY KEY(entry, code)
        );
    """)
    bank.initialize(db)
    billing.initialize(db)
    opening.initialize(db)
    closed_books.initialize(db)
    repeating.initialize(db)
    estimating.initialize(db)
    receipts.initialize(db)
    reversing.initialize(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        contacts.initialize(db)
        billing.initialize_payments(db)
        quantities.initialize(db)
        jobs.initialize(db)
        budgets.initialize(db)
        mailing.initialize(db)
        tax.initialize(db)
        purchasing.initialize(db)
        shipping.initialize(db)
        if not db.execute("SELECT 1 FROM accounts LIMIT 1").fetchone():
            db.executemany("INSERT INTO accounts VALUES(?,?,?)", accounts)
            db.executemany("INSERT INTO flow_roles VALUES(?,?)", (roles or {}).items())


def field(obj, key, limit):
    value = obj.get(key) if isinstance(obj, dict) else None
    if not isinstance(value, str) or not 0 < len(value.strip()) <= limit:
        raise ValueError(f"Provide a valid {key} (up to {limit} characters).")
    return value.strip()


def amount(raw):
    if raw == "":
        return 0
    if not isinstance(raw, str) or not re.fullmatch(r"[0-9]{1,10}(\.[0-9]{1,2})?", raw):
        raise ValueError("Use positive amounts with up to two decimal places.")
    dollars, _, fraction = raw.partition(".")
    return int(dollars) * 100 + int(fraction.ljust(2, "0"))


def save(db, route, obj, shared=None):
    with db:
        if route == "/close":
            db.execute("BEGIN IMMEDIATE")
            return closed_books.save(db, obj, field)
        if route == "/import":
            db.execute("BEGIN IMMEDIATE")
            return importing.apply(db, obj, field)
        if route == "/letterhead":
            db.execute("BEGIN IMMEDIATE")
            return billing.save_letterhead(db, obj, field)
        if route in ("/contacts", "/tax-rates"):
            db.execute("BEGIN IMMEDIATE")
            return (contacts if route == "/contacts" else tax).save(db, obj, field)
        if route in ("/documents", "/payments", "/credits", "/void"):
            db.execute("BEGIN IMMEDIATE")
            return billing.save(db, route, obj, field, amount, post, shared)
        if route == "/shipments/close":
            db.execute("BEGIN IMMEDIATE")
            return shipping.close(db, obj, shared, field)
        if route == "/jobs":
            db.execute("BEGIN IMMEDIATE")
            return jobs.save(db, obj, field)
        if route == "/budgets":
            db.execute("BEGIN IMMEDIATE")
            return budgets.save(db, obj, field, amount)
        if route == "/reverse":
            db.execute("BEGIN IMMEDIATE")
            return reversing.save(db, obj, field, post)
        if route == "/estimates":
            db.execute("BEGIN IMMEDIATE")
            return estimating.save(db, obj, field, amount)
        if route == "/receipts":
            db.execute("BEGIN IMMEDIATE")
            return receipts.save(db, obj, field)
        if route == "/repeats":
            db.execute("BEGIN IMMEDIATE")
            return repeating.save(db, obj, field, amount, post)
        if route == "/opening":
            db.execute("BEGIN IMMEDIATE")
            return opening.save(db, obj, field, amount, post)
        if route == "/flows":
            if not isinstance(obj, dict) or not obj:
                raise ValueError("Choose account classifications.")
            for code, role in obj.items():
                account = db.execute("SELECT kind FROM accounts WHERE code=?", (code,)).fetchone()
                if not account or role not in ("Operating", "Investing", "Financing", "Cash", "Review"):
                    raise ValueError("Invalid account classification.")
                if role == "Cash" and (account["kind"] != "Asset" or code == "1100"):
                    raise ValueError("Choose a cash asset other than accounts receivable.")
                db.execute("INSERT OR REPLACE INTO flow_roles VALUES(?,?)", (code, role))
            return
        if route == "/accounts":
            code, name, kind = field(obj, "code", 8), field(obj, "name", 80), field(obj, "kind", 12)
            if not re.fullmatch("[0-9]{3,8}", code) or kind not in TYPES:
                raise ValueError("Choose a type and a 3–8 digit account code.")
            db.execute("INSERT INTO accounts VALUES(?,?,?)", (code, name, kind))
            return

        day = billing.iso(field(obj, "date", 10))
        memo = field(obj, "description", 200)
        token = field(obj, "request_id", 64)
        rows = obj.get("lines")
        if not isinstance(rows, list) or not 2 <= len(rows) <= 100:
            raise ValueError("Include 2–100 lines.")
        lines = {}
        for row in rows:
            code = field(row, "code", 8)
            debit, credit = amount(row.get("debit")), amount(row.get("credit"))
            if bool(debit) == bool(credit):
                raise ValueError("Each line needs one positive debit or credit.")
            if code in lines:
                raise ValueError("Combine lines for the same account.")
            lines[code] = debit - credit
        if sum(lines.values()):
            raise ValueError("Debits and credits must match.")
        db.execute("BEGIN IMMEDIATE")
        post(db, day, memo, token, lines)


def post(db, day, memo, token, lines):
    """Insert within the caller's transaction, including any linked documents."""
    if len(lines) < 2 or sum(lines.values()) or not all(lines.values()):
        raise ValueError("A posting needs balanced nonzero lines.")
    closed_books.check(db, day)
    for code in lines:
        if db.execute("SELECT 1 FROM statements WHERE code=? AND finished IS NOT NULL AND end>=?",
                      (code, day)).fetchone():
            raise ValueError(f"Account {code} is reconciled through this date. Review the statement first.")
    entry = db.execute("INSERT INTO journal(day,memo,request_id) VALUES(?,?,?)",
                       (day, memo, token)).lastrowid
    db.executemany("INSERT INTO lines VALUES(?,?,?)",
                   ((entry, code, cents) for code, cents in lines.items()))
    return entry


def snapshot(db):
    with db:
        db.execute("BEGIN")
        accounts = [dict(row, balance=0) for row in db.execute(
            "SELECT * FROM accounts ORDER BY CAST(code AS INTEGER), code")]
        roles = dict(db.execute("SELECT code, role FROM flow_roles"))
        defaults = {"1000": "Cash", "1010": "Cash", "1500": "Investing",
                    "1100": "Operating", "2000": "Operating", "2100": "Operating"}
        for account in accounts:
            kind, code = account["kind"], account["code"]
            fallback = {"Equity": "Financing", "Revenue": "Operating", "Expense": "Operating"}
            account["role"] = roles.get(code, defaults.get(code, fallback.get(kind, "Review")))
        index = {a["code"]: a for a in accounts}
        entries = {r["id"]: dict(r, opening=bool(r["opening"]), lines=[]) for r in db.execute(
            """SELECT id,day,memo,o.entry IS NOT NULL opening FROM journal
               LEFT JOIN opening_entries o ON o.entry=id ORDER BY day DESC,id DESC""")}
        for row in db.execute("SELECT * FROM lines ORDER BY rowid"):
            index[row["code"]]["balance"] += row["cents"]
            entries[row["entry"]]["lines"].append(dict(code=row["code"], cents=str(row["cents"])))
        for a in accounts:
            a["balance"] = str(a["balance"])
        return dict(accounts=accounts, entries=list(entries.values()), types=TYPES,
                    documents=billing.documents(db), letterhead=billing.letterhead(db), opening=opening.status(db),
                    closed=closed_books.through(db), repeats=repeating.rows(db), bank=bank.waiting(db), estimates=estimating.rows(db), receipts=receipts.rows(db),
                    contacts=contacts.rows(db), tax_rates=tax.rows(db), bill_orders=purchasing.rows(db), invoice_shipments=shipping.rows(db), return_credits=shipping.credits(db),
                    reversals=reversing.rows(db), undone=reversing.undone(db), jobs=jobs.rows(db), budgets=budgets.rows(db), entry_jobs=jobs.assigned(db),
                    emails=mailing.rows(db))


ACTIONS = ("/accounts", "/entries", "/close", "/flows", "/pdf", "/bank", "/documents", "/repeats", "/payments", "/opening",
           "/contacts", "/tax-rates", "/void", "/import", "/import/files", "/payroll/file",
           "/credits", "/letterhead", "/invoice-pdf", "/statement-pdf", "/export", "/estimates", "/estimate-pdf", "/receipts", "/reverse", "/jobs", "/budgets", "/shipments/close")


def body_limit(path):
    if path == "/receipts":
        return 4400000  # A 3 MB file as text, and its name.
    return 4194304 if path in ("/pdf", "/bank", "/import", "/import/files") else 1048576 if path == "/opening" else 65536


def act(db, path, body, shared=None):
    """Run one action. Returns the response data, status and content type.

    shared is what Purchasing Manager has published, for a bill entered from one of its orders or a payment.
    For an invoice entered from a shipment it is what Shipping & Receiving and Production Demand Desk have published."""
    kind = "application/json"
    try:
        if path == "/bank":
            return bank.request(db, body, field, amount, post), 200, kind
        if path == "/export":
            if __package__:
                from . import exporting
            else:
                import exporting
            return exporting.books(db), 200, "application/zip"
        if path == "/import/files":
            return importing.prepare(db, importing.from_files(body, field)), 200, kind
        if path == "/payroll/file":
            return payroll.prepare(db, body, field), 200, kind
        if path in ("/pdf", "/invoice-pdf", "/statement-pdf", "/estimate-pdf"):
            try:
                if __package__:
                    from .invoice_pdf import render, render_statement
                    from .ledger_pdf import render_pdf
                else:
                    from invoice_pdf import render, render_statement
                    from ledger_pdf import render_pdf
            except ImportError:
                return "Install requirements.txt and run Ledger in its virtual environment.", 503, kind
            if path == "/pdf":
                return render_pdf(body), 200, "application/pdf"
            business = billing.letterhead(db)
            if not business:
                raise ValueError("Add your business details first.")
            if path == "/statement-pdf":
                return render_statement(business, billing.statement(db, body, field)), 200, "application/pdf"
            if path == "/estimate-pdf":
                return render(business, estimating.sheet(db, body.get("estimate") if isinstance(body, dict) else None)), 200, "application/pdf"
            return render(business, billing.invoice(db, body.get("document") if isinstance(body, dict) else None)), 200, "application/pdf"
        save(db, path, body, shared)
    except (ValueError, csv.Error) as error:
        return str(error), 400, kind
    except sqlite3.IntegrityError:
        if path in ("/documents", "/payments", "/credits", "/opening"):
            return "Duplicate document number, payment reference or posting. Refresh and verify.", 409, kind
        return "Check for a duplicate account, repeated submission or unknown account.", 409, kind
    return True, 201, kind


class Handler(BaseHTTPRequestHandler):
    def reply(self, data, status=200, mime="application/json", shown=None):
        stream = hasattr(data, "read")  # An export is a file, because it can be larger than memory.
        body = data if stream or isinstance(data, bytes) else json.dumps(data).encode()
        if mime == "text/html" and hasattr(self.server, "guard"):
            body = self.server.guard.page(body, self.headers.get("Accept", ""))
        size = data.seek(0, 2) if stream else len(body)
        self.send_response(status)
        self.send_header("Content-Type", mime if mime in ("application/pdf", "application/zip", "image/jpeg", "image/png") else mime + "; charset=utf-8")
        self.send_header("Content-Length", str(size))
        self.send_header("X-Content-Type-Options", "nosniff")
        if shown:
            self.send_header("Content-Disposition", shown)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        if stream:
            with data:
                data.seek(0)
                shutil.copyfileobj(data, self.wfile)
        else:
            self.wfile.write(body)

    def allowed(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return self.headers.get("Host") == host and self.headers.get("Origin", "http://" + host) == "http://" + host

    def restart_control(self):
        guard = getattr(self.server, "guard", None)
        if guard and self.allowed():
            result = guard.control(self.path, self.command, self.headers.get("Sec-Fetch-Site"),
                                   self.headers.get("X-Suite-Page"))
            if result:
                self.reply(*result)
                return True
        return False

    def do_GET(self):
        if self.restart_control():
            return
        if not self.allowed():
            return self.reply("Use the local app address.", 403)
        if self.path.startswith("/receipts/"):
            with closing(connect()) as db:
                found = receipts.read(db, self.path[10:])
            return self.reply(found[0], mime=found[1], shown=found[2]) if found else self.reply("That file is not here.", 404)
        if self.path == "/books":
            with closing(connect()) as db:
                return self.reply(snapshot(db))
        files = {"/help": ("help.html", "text/html"), "/help.css": ("help.css", "text/css"), "/help.js": ("help.js", "text/javascript"),
                 "/charts.js": ("charts.js", "text/javascript"),
                 "/pictures.js": ("pictures.js", "text/javascript"),
                 "/importing.js": ("importing.js", "text/javascript"),
                 "/contacts.js": ("contacts.js", "text/javascript"),
                 "/tax.js": ("tax.js", "text/javascript"),
                 "/opening.js": ("opening.js", "text/javascript"),
                 "/repeating.js": ("repeating.js", "text/javascript"),
                 "/home.js": ("home.js", "text/javascript"),
                 "/jobs.js": ("jobs.js", "text/javascript"),
                 "/budgets.js": ("budgets.js", "text/javascript"),
                 "/receipts.js": ("receipts.js", "text/javascript"),
                 "/estimating.js": ("estimating.js", "text/javascript"),
                 "/shipping.js": ("shipping.js", "text/javascript"),
                 "/purchasing.js": ("purchasing.js", "text/javascript"),
                 "/aging.js": ("aging.js", "text/javascript"),
                 "/billing.js": ("billing.js", "text/javascript"),
                 "/qwen.js": ("qwen.js", "text/javascript"), "/qwen.css": ("qwen.css", "text/css"),
                 "/bank.js": ("bank.js", "text/javascript"), "/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
                 "/icon.svg": ("icon.svg", "image/svg+xml"), "/style.css": ("style.css", "text/css")}
        if self.path not in files:
            return self.reply("Unknown page", 404)
        name, mime = files[self.path]
        self.reply((ROOT / name).read_bytes(), mime=mime)

    def do_POST(self):
        if self.restart_control():
            return
        if not self.allowed() or self.headers.get_content_type() != "application/json":
            return self.reply("Invalid request.", 403)
        if self.path == "/api/qwen":
            if not self.headers.get("Origin") or self.headers.get("X-Suite-Question") != "1":
                return self.reply("Invalid request.", 403)
            if __package__:
                from .local_qwen import ask
            else:
                from local_qwen import ask
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 16384:
                    raise ValueError()
                return self.reply(*ask(json.loads(self.rfile.read(size))))
            except (ValueError, RecursionError):
                return self.reply("Invalid question.", 400)
        if self.path == "/api/suite-drafts":
            if not self.headers.get("Origin") or self.headers.get("X-Suite-Drafts") != "1":
                return self.reply("Invalid request.", 403)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 1048576:
                    raise ValueError()
                if __package__:
                    from .suite_drafts import ledger
                else:
                    from suite_drafts import ledger
                return self.reply(*ledger(json.loads(self.rfile.read(size))))
            except (ValueError, RecursionError):
                return self.reply("Invalid draft.", 400)
        if self.path not in ACTIONS:
            return self.reply("Unknown action.", 404)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= body_limit(self.path):
                raise ValueError("Invalid request size.")
            body = json.loads(self.rfile.read(size))
        except ValueError as error:
            return self.reply(str(error), 400)
        with closing(connect()) as db:
            self.reply(*act(db, self.path, body))


if __name__ == "__main__":
    DB.parent.mkdir(exist_ok=True)
    with closing(connect()) as connection:
        initialize(connection)
    with ThreadingHTTPServer(("127.0.0.1", 8765), Handler) as server:
        request_startup_backup()
        print("Open http://127.0.0.1:8765/  ·  Ctrl+C to stop", flush=True)
        if __package__:
            from .suite_restart import Guard
        else:
            from suite_restart import Guard
        server.guard = Guard()
        server.guard.serve_desktop(server)
