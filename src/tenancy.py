"""People, companies, change history and backups for the online edition.

Each company's books live in a separate SQLite file. The directory database holds only
sign-ins and memberships. One server process owns the data folder.
"""
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import closing, contextmanager, suppress
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from . import app, receipts, starters, twostep
else:
    import app
    import receipts
    import starters
    import twostep

APPS = dict(purchasing="Purchasing Manager", shipping="Shipping & Receiving")  # Each has a table of the same name.
ROLES = ("owner", "bookkeeper", "accountant")
SESSION_SECONDS = 14 * 86400
INVITE_SECONDS = 7 * 86400
RESET_SECONDS = 3600
COMPANY_LIMIT = 20
SCRYPT = dict(n=2**14, r=8, p=5)
REPORT = "not-recovered.txt"  # In the data folder after an incomplete recovery.
BACKUP_NAME = re.compile(r"\d{8}T\d{12}Z-(daily|manual|safety)\.sqlite3")


class Denied(Exception):
    """Missing, or not available to this person. Callers do not reveal which."""


class Throttled(Exception):
    pass


class UnknownEmail(ValueError):
    pass


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    return salt.hex() + ":" + hashlib.scrypt(password.encode(), salt=salt, **SCRYPT).hex()


def check_password(password, stored):
    return hmac.compare_digest(hash_password(password, bytes.fromhex(stored.partition(":")[0])), stored)


def clean_email(value):
    if not isinstance(value, str) or len(value) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value.strip()):
        raise ValueError("Enter a valid email address.")
    return value.strip().lower()


def clean_password(value):
    if not isinstance(value, str) or not 12 <= len(value) <= 200:
        raise ValueError("Use a password of 12 to 200 characters.")
    return value


def private_dir(path):
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


# Change history. Triggers record every row change inside the transaction that makes it, so
# no route, including one added later, can change the books without a matching record.
def install_audit(db):
    db.commit()
    db.execute("BEGIN IMMEDIATE")
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS audit(
            id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            user INTEGER NOT NULL, actor TEXT NOT NULL, request TEXT NOT NULL, action TEXT NOT NULL,
            item TEXT NOT NULL, change TEXT NOT NULL, old TEXT, new TEXT)""")
        for (name,) in list(db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name GLOB 'audit_*'")):
            db.execute(f'DROP TRIGGER "{name}"')
        for change in ("UPDATE", "DELETE"):
            db.execute(f"""CREATE TRIGGER audit_keep_{change} BEFORE {change} ON audit
                           BEGIN SELECT RAISE(ABORT, 'Change history is permanent.'); END""")
        tables = [r[0] for r in db.execute("""SELECT name FROM sqlite_master
            WHERE type='table' AND name NOT GLOB 'sqlite_*' AND name!='audit'""")]
        for table in tables:
            columns = [r["name"] for r in db.execute(f'PRAGMA table_info("{table}")')]

            def values(row):
                return "json_object(" + ",".join(f"'{c}',{row}.\"{c}\"" for c in columns) + ")"
            for change, old, new in (("INSERT", "NULL", values("NEW")),
                                     ("UPDATE", values("OLD"), values("NEW")),
                                     ("DELETE", values("OLD"), "NULL")):
                db.execute(f"""CREATE TRIGGER "audit_{table}_{change}" AFTER {change} ON "{table}" BEGIN
                    INSERT INTO audit(user,actor,request,action,item,change,old,new) VALUES(
                    ledger_context(0),ledger_context(1),ledger_context(2),ledger_context(3),
                    '{table}','{change}',{old},{new}); END""")


def verify(db):
    """Raise unless a set of books is readable, consistent and balanced."""
    if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("The books failed an integrity check.")
    if db.execute("SELECT 1 FROM lines GROUP BY entry HAVING sum(cents)!=0").fetchone():
        raise ValueError("The books contain an unbalanced entry.")


def check_directory(db):
    db.execute("SELECT 1 FROM users, companies").fetchone()  # An emptied file opens without an error.
    if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise ValueError("The sign-in directory failed an integrity check.")


def readable(path, check):
    """Whether a backup opens and passes its check. Looks only at the backup, so a full disk never counts as damage."""
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)) as db:
            check(db)
        return True
    except (ValueError, sqlite3.Error):
        return False


class Store:
    def __init__(self, root, backups=None):
        self.root = private_dir(Path(root))
        self.books_dir = private_dir(self.root / "books")
        self.backup_dir = private_dir(Path(backups) if backups else self.root / "backups")
        self.ready, self.locks, self.guard = set(), {}, threading.Lock()
        self.backup_errors = {}  # Why a company's automatic backup last failed, until one works.
        self.dummy = hash_password(secrets.token_hex(16))
        with closing(self.directory()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS users(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL, password TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS companies(
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS members(
                    company TEXT NOT NULL REFERENCES companies(id), user INTEGER NOT NULL REFERENCES users(id),
                    role TEXT NOT NULL CHECK(role IN ('owner','bookkeeper','accountant')),
                    PRIMARY KEY(company,user));
                CREATE TABLE IF NOT EXISTS sessions(
                    token TEXT PRIMARY KEY, user INTEGER NOT NULL REFERENCES users(id), expires INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS invites(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT UNIQUE NOT NULL,
                    company TEXT NOT NULL REFERENCES companies(id), role TEXT NOT NULL,
                    label TEXT NOT NULL, expires INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS resets(
                    token TEXT PRIMARY KEY, user INTEGER NOT NULL REFERENCES users(id), expires INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS attempts(key TEXT NOT NULL, at INTEGER NOT NULL);
                CREATE INDEX IF NOT EXISTS attempts_key ON attempts(key,at);
                CREATE TABLE IF NOT EXISTS purchasing(
                    id INTEGER PRIMARY KEY CHECK(id=1), company TEXT NOT NULL REFERENCES companies(id));
                CREATE TABLE IF NOT EXISTS shipping(
                    id INTEGER PRIMARY KEY CHECK(id=1), company TEXT NOT NULL REFERENCES companies(id));
            """)
            db.execute("""CREATE TABLE IF NOT EXISTS recovery_codes(
                user INTEGER NOT NULL REFERENCES users(id), code TEXT NOT NULL, PRIMARY KEY(user,code))""")
            for table, column in (("companies", "kind TEXT"), ("companies", "two_step INTEGER NOT NULL DEFAULT 0"),
                                  ("users", "secret TEXT"), ("users", "pending TEXT"),
                                  ("users", "used_step INTEGER NOT NULL DEFAULT 0")):
                if column.split()[0] not in {r["name"] for r in db.execute(f"PRAGMA table_info({table})")}:
                    with db:
                        db.execute(f"ALTER TABLE {table} ADD COLUMN {column}")

    def directory(self):
        return app.connect(self.root / "directory.sqlite3")

    @contextmanager
    def change(self):
        """One directory transaction that takes the write lock before reading."""
        with closing(self.directory()) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db

    # Sign-in

    def limit(self, *rules):
        """Count an attempt against each (key, maximum, seconds) and stop when one is used up."""
        now = int(time.time())
        with self.change() as db:
            db.execute("DELETE FROM attempts WHERE at<?", (now - 86400,))
            blocked = any(db.execute("SELECT count(*) FROM attempts WHERE key=? AND at>?",
                                     (key, now - seconds)).fetchone()[0] >= most for key, most, seconds in rules)
            if not blocked:
                db.executemany("INSERT INTO attempts VALUES(?,?)", [(key, now) for key in {rule[0] for rule in rules}])
        if blocked:
            raise Throttled("Too many attempts. Wait 15 minutes and try again.")

    def register(self, email, name, password, invite=None, open_signup=True):
        email, password = clean_email(email), hash_password(clean_password(password))
        name = app.field(dict(name=name), "name", 80)
        with self.change() as db:
            if not open_signup and not self.find_invite(db, invite):
                raise ValueError("Ask a company owner for an invitation link.")
            if db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
                raise ValueError("That email already has an account. Sign in instead.")
            return db.execute("INSERT INTO users(email,name,password) VALUES(?,?,?)",
                              (email, name, password)).lastrowid

    def login(self, email, password, address=None, code=None):
        """Return the user, or None when the password is right but a two-step code is still needed."""
        email = clean_email(email)
        if not isinstance(password, str) or len(password) > 200:
            raise ValueError("Email or password is incorrect.")
        rules = [(f"login:{email}:{address}", 10, 900), (f"login:{email}", 50, 900)]
        if address:
            rules.append((f"login-from:{address}", 100, 900))
        self.limit(*rules)
        with closing(self.directory()) as db:
            user = db.execute("SELECT id,password,secret FROM users WHERE email=?", (email,)).fetchone()
        # Hash either way so response time does not reveal which emails have accounts.
        if not check_password(password, user["password"] if user else self.dummy) or not user:
            raise ValueError("Email or password is incorrect.")
        if user["secret"]:
            if not code:
                return None
            self.use_code(user["id"], code)
        with self.change() as db:
            db.execute("DELETE FROM attempts WHERE key=?", (rules[0][0],))
        return user["id"]

    def confirm_password(self, user, password):
        self.limit((f"password:{user}", 10, 900))
        with closing(self.directory()) as db:
            stored = db.execute("SELECT password FROM users WHERE id=?", (user,)).fetchone()[0]
        if not isinstance(password, str) or len(password) > 200 or not check_password(password, stored):
            raise ValueError("Current password is incorrect.")

    # Two-step sign-in

    def use_code(self, user, code):
        """Accept an authenticator or recovery code once, or raise."""
        key = f"code:{user}"
        self.limit((key, 10, 900), (key, 30, 86400))
        code = twostep.clean(code)
        with self.change() as db:
            row = db.execute("SELECT secret,used_step FROM users WHERE id=?", (user,)).fetchone()
            step = row["secret"] and twostep.matching_step(row["secret"], code, time.time(), row["used_step"])
            if step:
                db.execute("UPDATE users SET used_step=? WHERE id=?", (step, user))
            elif not db.execute("DELETE FROM recovery_codes WHERE user=? AND code=?", (user, digest(code))).rowcount:
                raise ValueError("That code is incorrect or was already used.")
            db.execute("DELETE FROM attempts WHERE key=?", (key,))

    def start_two_step(self, user, password):
        self.confirm_password(user, password)
        secret = twostep.new_secret()
        with self.change() as db:
            if db.execute("UPDATE users SET pending=? WHERE id=? AND secret IS NULL", (secret, user)).rowcount != 1:
                raise ValueError("Two-step sign-in is already on.")
        return secret

    def finish_two_step(self, user, code):
        """Turn it on once a code proves the app is set up. Returns recovery codes, shown only now."""
        self.limit((f"setup:{user}", 20, 900))
        codes = twostep.recovery_codes()
        with self.change() as db:
            pending = db.execute("SELECT pending FROM users WHERE id=?", (user,)).fetchone()["pending"]
            step = pending and twostep.matching_step(pending, twostep.clean(code), time.time(), 0)
            if not step:
                raise ValueError("That code is incorrect. Check that your phone's time is set automatically.")
            db.execute("UPDATE users SET secret=pending, pending=NULL, used_step=? WHERE id=?", (step, user))
            db.execute("DELETE FROM recovery_codes WHERE user=?", (user,))
            db.executemany("INSERT INTO recovery_codes VALUES(?,?)", [(user, digest(twostep.clean(c))) for c in codes])
            db.execute("DELETE FROM sessions WHERE user=?", (user,))
        return codes

    def stop_two_step(self, user, password, code):
        self.confirm_password(user, password)
        self.use_code(user, code)
        with self.change() as db:
            self.clear_two_step(db, user)

    def clear_two_step(self, db, user):
        db.execute("UPDATE users SET secret=NULL, pending=NULL, used_step=0 WHERE id=?", (user,))
        db.execute("DELETE FROM recovery_codes WHERE user=?", (user,))

    def turn_off_two_step(self, email):
        """For the server operator, after checking who is asking."""
        with self.change() as db:
            user = db.execute("SELECT id FROM users WHERE email=?", (clean_email(email),)).fetchone()
            if not user:
                raise ValueError("No account uses that email.")
            self.clear_two_step(db, user["id"])
            db.execute("DELETE FROM sessions WHERE user=?", (user["id"],))

    def require_two_step(self, company, user, required):
        if required and not user["two_step"]:
            raise ValueError("Turn on two-step sign-in for yourself first.")
        with self.change() as db:
            self.require_owner(db, company, user)
            db.execute("UPDATE companies SET two_step=? WHERE id=?", (required, company))
        self.note(company, user, "/team/two-step", new="Required" if required else "Optional")

    def start_session(self, user):
        token, now = secrets.token_urlsafe(32), int(time.time())
        with self.change() as db:
            db.execute("DELETE FROM sessions WHERE expires<?", (now,))
            db.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), user, now + SESSION_SECONDS))
        return token

    def session_user(self, token):
        with closing(self.directory()) as db:
            return db.execute("""SELECT u.id,u.email,u.name,u.secret IS NOT NULL two_step FROM sessions s JOIN users u ON u.id=s.user
                                 WHERE s.token=? AND s.expires>?""", (digest(token or ""), int(time.time()))).fetchone()

    def end_session(self, token):
        with self.change() as db:
            db.execute("DELETE FROM sessions WHERE token=?", (digest(token or ""),))

    def set_password(self, db, user, password):
        db.execute("UPDATE users SET password=? WHERE id=?", (password, user))
        db.execute("DELETE FROM sessions WHERE user=?", (user,))
        db.execute("DELETE FROM resets WHERE user=?", (user,))

    def change_password(self, user, current, new):
        self.confirm_password(user, current)
        hashed = hash_password(clean_password(new))
        with self.change() as db:
            self.set_password(db, user, hashed)

    def add_user(self, email, name):
        """Create an account that nobody can use until its one-time link sets a password."""
        self.register(email, name, secrets.token_urlsafe(32))
        return self.reset_token(email)

    def reset_token(self, email):
        with self.change() as db:
            user = db.execute("SELECT id FROM users WHERE email=?", (clean_email(email),)).fetchone()
            if not user:
                raise UnknownEmail("No account uses that email.")
            token = secrets.token_urlsafe(32)
            db.execute("DELETE FROM resets WHERE expires<?", (int(time.time()),))
            db.execute("INSERT INTO resets VALUES(?,?,?)", (digest(token), user["id"], int(time.time()) + RESET_SECONDS))
            return token

    def reset_password(self, token, new):
        hashed = hash_password(clean_password(new))
        with self.change() as db:
            row = db.execute("SELECT user FROM resets WHERE token=? AND expires>?",
                             (digest(str(token)), int(time.time()))).fetchone()
            if not row:
                raise ValueError("This reset link has expired or was already used.")
            self.set_password(db, row["user"], hashed)

    # Companies and people

    def companies(self, user):
        with closing(self.directory()) as db:
            return [dict(r) for r in db.execute("""SELECT c.id,c.name,m.role FROM members m
                JOIN companies c ON c.id=m.company WHERE m.user=? ORDER BY c.name COLLATE NOCASE""", (user,))]

    def membership(self, user, company):
        with closing(self.directory()) as db:
            row = db.execute("""SELECT c.id,c.name,c.kind,c.two_step,m.role FROM members m JOIN companies c ON c.id=m.company
                                WHERE m.user=? AND m.company=?""", (user, company)).fetchone()
        if not row:
            raise Denied()
        return dict(row)

    def create_company(self, user, name, kind="sole", sells="both", partners=None):
        starter = starters.build(kind, sells, partners)
        name, company = app.field(dict(name=name), "name", 100), secrets.token_hex(8)
        with self.change() as db:
            if db.execute("SELECT count(*) FROM members WHERE user=? AND role='owner'",
                          (user["id"],)).fetchone()[0] >= COMPANY_LIMIT:
                raise ValueError(f"One person can own up to {COMPANY_LIMIT} companies.")
            db.execute("INSERT INTO companies(id,name,kind) VALUES(?,?,?)", (company, name, kind))
            db.execute("INSERT INTO members VALUES(?,?,'owner')", (company, user["id"]))
        with self.lock(company), closing(self.books(company, user, "/companies", starter)) as db:
            self.write_note(db, new=name)
        return company

    def find_invite(self, db, token):
        return db.execute("""SELECT i.*,c.name FROM invites i JOIN companies c ON c.id=i.company
            WHERE i.token=? AND i.expires>?""", (digest(str(token)), int(time.time()))).fetchone()

    def invite_details(self, token):
        with closing(self.directory()) as db:
            row = self.find_invite(db, token)
        if not row:
            raise ValueError("This invitation has expired, was cancelled or was already used.")
        return dict(id=row["company"], company=row["name"], role=row["role"])

    def invite(self, company, user, role, label):
        if role not in ROLES:
            raise ValueError("Choose a role.")
        label, token = app.field(dict(name=label), "name", 100), secrets.token_urlsafe(32)
        with self.change() as db:
            self.require_owner(db, company, user)
            db.execute("DELETE FROM invites WHERE expires<?", (int(time.time()),))
            db.execute("INSERT INTO invites(token,company,role,label,expires) VALUES(?,?,?,?,?)",
                       (digest(token), company, role, label, int(time.time()) + INVITE_SECONDS))
        self.note(company, user, "/team/invite", new=f"{label} · {role}")
        return token

    def cancel_invite(self, company, user, key):
        with self.change() as db:
            self.require_owner(db, company, user)
            row = db.execute("SELECT label FROM invites WHERE id=? AND company=?", (key, company)).fetchone()
            if not row:
                raise ValueError("That invitation is no longer open.")
            db.execute("DELETE FROM invites WHERE id=?", (key,))
        self.note(company, user, "/team/cancel", old=row["label"])

    def accept(self, user, token):
        with self.change() as db:
            row = self.find_invite(db, token)
            if not row:
                raise ValueError("This invitation has expired, was cancelled or was already used.")
            if db.execute("SELECT 1 FROM members WHERE company=? AND user=?", (row["company"], user["id"])).fetchone():
                raise ValueError("You already have access to this company.")
            db.execute("INSERT INTO members VALUES(?,?,?)", (row["company"], user["id"], row["role"]))
            db.execute("DELETE FROM invites WHERE id=?", (row["id"],))
        self.note(row["company"], user, "/team/join", new=row["role"])
        return row["company"]

    def team(self, company):
        with closing(self.directory()) as db:
            return dict(
                members=[dict(r) for r in db.execute("""SELECT u.id,u.name,u.email,m.role,u.secret IS NOT NULL two_step FROM members m
                    JOIN users u ON u.id=m.user WHERE m.company=? ORDER BY u.name COLLATE NOCASE""", (company,))],
                invites=[dict(r) for r in db.execute("""SELECT id,label,role,expires FROM invites
                    WHERE company=? AND expires>? ORDER BY id""", (company, int(time.time())))])

    def require_owner(self, db, company, user):
        # Rechecked under the write lock in case access was removed while the request waited.
        if not db.execute("SELECT 1 FROM members WHERE company=? AND user=? AND role='owner'",
                          (company, user["id"])).fetchone():
            raise Denied()

    def set_role(self, company, user, person, role):
        """Change a member's role, or remove the member when role is None."""
        if role is not None and role not in ROLES:
            raise ValueError("Choose a role.")
        with self.change() as db:
            self.require_owner(db, company, user)
            row = db.execute("""SELECT m.role,u.email FROM members m JOIN users u ON u.id=m.user
                                WHERE m.company=? AND m.user=?""", (company, person)).fetchone()
            if not row:
                raise ValueError("That person no longer has access.")
            owners = db.execute("SELECT count(*) FROM members WHERE company=? AND role='owner'", (company,)).fetchone()[0]
            if row["role"] == "owner" and role != "owner" and owners == 1:
                raise ValueError("Make someone else an owner first. A company needs at least one.")
            if role:
                db.execute("UPDATE members SET role=? WHERE company=? AND user=?", (role, company, person))
            else:
                db.execute("DELETE FROM members WHERE company=? AND user=?", (company, person))
        self.note(company, user, "/team/role" if role else "/team/remove",
                  old=f"{row['email']} · {row['role']}", new=role and f"{row['email']} · {role}")

    # The other apps: purchasing or shipping. Their files belong to one business, so one company uses them.

    def linked(self, app, company):
        """Whether this company uses that app's files, and whether its owner may choose to."""
        with closing(self.directory()) as db:
            return self.link_state(db, app, company)

    def linked_company(self, app):
        """The company that uses that app's files, if any."""
        with closing(self.directory()) as db:
            row = db.execute(f"SELECT company FROM {app}").fetchone()
            return row and row["company"]

    def link_state(self, db, app, company):
        row = db.execute(f"SELECT company FROM {app}").fetchone()
        only = db.execute("SELECT count(*) FROM companies").fetchone()[0] == 1
        return dict(connected=bool(row) and row["company"] == company, available=not row and only)

    def connect_app(self, app, company, user, on):
        """With several companies, the owner of one could read another's orders, so then only the server operator chooses."""
        with self.change() as db:
            self.require_owner(db, company, user)
            state = self.link_state(db, app, company)
            if on and not state["connected"]:
                if not state["available"]:
                    raise ValueError(f"This Ledger has more than one company. Whoever runs it chooses which one reads {APPS[app]}.")
                db.execute(f"INSERT INTO {app} VALUES(1,?)", (company,))
            elif not on and state["connected"]:
                db.execute(f"DELETE FROM {app}")
        self.note(company, user, f"/{app}/connect", new="On" if on else "Off")

    def assign_app(self, app, name):
        """For the server operator. Takes a company's name, or the code in its web address when names repeat."""
        with self.change() as db:
            found = db.execute("SELECT id,name FROM companies WHERE id=?1 OR name=?1 COLLATE NOCASE", (name,)).fetchall()
            if len(found) != 1:
                raise ValueError("Several companies have that name. Use the code after /c/ in the company's web address." if found
                                 else "No company has that name.")
            db.execute(f"INSERT OR REPLACE INTO {app} VALUES(1,?)", (found[0]["id"],))
        self.note(found[0]["id"], dict(id=0, name="Ledger", email="server operator"), f"/{app}/connect", new="On")
        return found[0]["name"]

    # Books

    def lock(self, company):
        with self.guard:
            return self.locks.setdefault(company, threading.RLock())

    def open_file(self, path, user, action):
        context = (user["id"], f"{user['name']} <{user['email']}>", secrets.token_hex(8), action)
        db = app.connect(path)
        db.execute("PRAGMA recursive_triggers = ON")  # INSERT OR REPLACE also records the old row.
        db.create_function("ledger_context", 1, lambda i: context[i])
        return db

    def books(self, company, user, action, starter=()):
        """Open a company's books. Callers check membership first."""
        path = self.books_dir / f"{company}.sqlite3"
        with self.lock(company):
            if company not in self.ready:
                self.prepare(path, starter)
                self.ready.add(company)
            return self.open_file(path, user, action)

    def prepare(self, path, starter=()):
        """Create or upgrade a set of books. The history credits upgrades to Ledger, not to a person."""
        with closing(self.open_file(path, dict(id=0, name="Ledger", email="automatic upgrade"), "/upgrade")) as db:
            app.initialize(db, *starter)
            install_audit(db)
        os.chmod(path, 0o600)

    def note(self, company, user, action, old=None, new=None):
        # Hold the lock until the event is saved. A restore replaces the file, so an event
        # written between its copy of the history and the swap would otherwise be lost.
        with self.lock(company), closing(self.books(company, user, action)) as db:
            self.write_note(db, old, new)

    def write_note(self, db, old=None, new=None):
        with db:
            db.execute("""INSERT INTO audit(user,actor,request,action,item,change,old,new) VALUES(
                ledger_context(0),ledger_context(1),ledger_context(2),ledger_context(3),'company','EVENT',?,?)""",
                       (old, new))

    def history(self, company, user, before=None):
        """Recent changes grouped by request, with up to 40 rows of detail each."""
        if before is not None and (type(before) is not int or not 0 < before < 2**63):
            raise ValueError("Invalid page.")
        with closing(self.books(company, user, "/history")) as db:
            rows = list(db.execute("""
                WITH recent AS (SELECT request, max(id) last FROM audit GROUP BY request
                                HAVING last<? ORDER BY last DESC LIMIT 50),
                numbered AS (SELECT a.*, r.last, row_number() OVER (PARTITION BY a.request ORDER BY a.id) n,
                             count(*) OVER (PARTITION BY a.request) total
                             FROM audit a JOIN recent r ON r.request=a.request)
                SELECT * FROM numbered WHERE n<=40 ORDER BY last DESC, id""", (before or 2**63 - 1,)))
        groups = {}
        for r in rows:
            group = groups.setdefault(r["request"], dict(id=r["last"], at=r["at"], actor=r["actor"],
                                                         action=r["action"], total=r["total"], rows=[]))
            group["rows"].append({k: r[k] for k in ("item", "change", "old", "new")})
        return list(groups.values())

    # Backups

    def backups(self, company):
        folder = self.backup_dir / company
        if not folder.is_dir():
            return []
        return [dict(name=p.name, kind=BACKUP_NAME.fullmatch(p.name)[1], size=p.stat().st_size,
                     at=datetime.strptime(p.name[:21], "%Y%m%dT%H%M%S%f").strftime("%Y-%m-%d %H:%M:%S"))
                for p in sorted(folder.iterdir(), reverse=True) if BACKUP_NAME.fullmatch(p.name)]

    def backup_path(self, company, name):
        if name not in {b["name"] for b in self.backups(company)}:
            raise ValueError("That backup is no longer available.")
        return self.backup_dir / company / name

    def copy_verified(self, source, target, check):
        """Write beside the target and rename, so an interrupted copy never looks complete."""
        partial = target.with_suffix(".partial")
        partial.unlink(missing_ok=True)
        try:
            # mode=rw refuses a missing source instead of creating an empty one.
            with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=rw", uri=True)) as live, closing(sqlite3.connect(partial)) as copy:
                live.backup(copy)
                check(copy)
            os.chmod(partial, 0o600)
            os.replace(partial, target)
        finally:
            partial.unlink(missing_ok=True)

    def copy_books(self, source, target, source_files, target_files, *, repair_live=False):
        """Publish the books once their receipts are copied and checked. Returns the receipts that have no good copy."""
        lost = []

        def check_snapshot(db):
            verify(db)
            lost.extend(receipts.copy_snapshot(db, source_files, target_files, repair_live=repair_live))

        self.copy_verified(source, target, check_snapshot)
        return lost

    # Which attached files have no good backup, kept beside the books so the nightly command and the site both see it.

    def warning_path(self, company):
        return self.books_dir / f"{company}.warning"

    def backup_warning(self, company):
        try:
            return self.warning_path(company).read_text(encoding="utf-8")
        except FileNotFoundError:
            return None

    def warn(self, company, lost):
        path = self.warning_path(company)
        if lost:
            path.write_text("\n".join(receipts.explain(file, company) for file in lost), encoding="utf-8")
            os.chmod(path, 0o600)
        else:
            path.unlink(missing_ok=True)

    def check_files(self, company):
        """Copy any attached file the backups still need, and update the warning."""
        with self.lock(company):
            live = self.books_dir / f"{company}.sqlite3"
            with closing(sqlite3.connect(live.resolve().as_uri() + "?mode=rw", uri=True)) as db:
                self.warn(company, receipts.copy_snapshot(db, receipts.folder(live), private_dir(self.backup_dir / company) / "files"))

    def back_up(self, company, kind="daily", protect=None):
        folder = private_dir(self.backup_dir / company)
        name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f") + f"Z-{kind}.sqlite3"
        with self.lock(company):
            source = self.books_dir / f"{company}.sqlite3"
            self.warn(company, self.copy_books(source, folder / name, receipts.folder(source), folder / "files"))
        self.backup_errors.pop(company, None)
        self.prune(company, protect)
        return name

    def prune(self, company, protect=None):
        """Keep 35 daily backups, the first of each of the last 12 months, and 20 of each other kind."""
        files = self.backups(company)
        daily = [b["name"] for b in files if b["kind"] == "daily"]
        months = {}
        for name in daily:
            months[name[:6]] = name
        keep = {protect} | set(daily[:35]) | set(sorted(months.values(), reverse=True)[:12])
        for kind in ("manual", "safety"):
            keep |= set([b["name"] for b in files if b["kind"] == kind][:20])
        for b in files:
            if b["name"] not in keep:
                (self.backup_dir / company / b["name"]).unlink()

    def restore(self, company, user, name):
        """Return books to a backup. Current books are saved first and the history is never rewound."""
        source, live = self.backup_path(company, name), self.books_dir / f"{company}.sqlite3"
        staged = self.root / f"restore-{company}.sqlite3"
        with self.lock(company):
            safety = self.back_up(company, "safety", protect=name)
            try:
                self.copy_books(source, staged, source.parent / "files", receipts.folder(live), repair_live=True)
                # Bring the history forward before upgrading, because an upgrade adds to it.
                with closing(sqlite3.connect(staged)) as db:
                    db.execute("ATTACH ? AS live", (str(live),))
                    with db:
                        db.execute("""INSERT INTO audit SELECT * FROM live.audit
                                      WHERE id>(SELECT coalesce(max(id),0) FROM main.audit)""")
                self.prepare(staged)
                with closing(self.open_file(staged, user, "/backups/restore")) as db:
                    self.write_note(db, old=safety, new=name)
                    verify(db)
                with closing(sqlite3.connect(staged)) as new, closing(sqlite3.connect(live)) as current:
                    new.backup(current)
            finally:
                staged.unlink(missing_ok=True)
            # The restored books can list other files than the ones just backed up. They are back whether or not this works.
            with suppress(OSError, ValueError, sqlite3.Error):
                self.check_files(company)
        return safety

    def back_up_due(self, age=86400):
        """Back up everything changed since its last daily copy. Returns failures and files not in the backups, without stopping."""
        failures = []
        with closing(self.directory()) as db:
            companies = [r[0] for r in db.execute("SELECT id FROM companies")]
        for company in companies:
            try:
                if self.backup_warning(company):
                    self.check_files(company)
                last = next((b["name"] for b in self.backups(company) if b["kind"] == "daily"), None)
                if last:
                    taken = (self.backup_dir / company / last).stat().st_mtime
                    changed = (self.books_dir / f"{company}.sqlite3").stat().st_mtime > taken
                    due = changed and time.time() - taken >= age
                if not last or due:
                    self.back_up(company)
                self.backup_errors.pop(company, None)
            except (OSError, ValueError, sqlite3.Error) as error:
                failures.append((company, error))
                # An owner reads this. Other errors can name folders on the server, so they stay in its log.
                self.backup_errors[company] = str(error) if isinstance(error, ValueError) else (
                    "The copy could not be written. Whoever runs Ledger can find the reason in its log.")
            if warning := self.backup_warning(company):
                failures.append((company, ValueError(f"Some attached files are not in the backup. {warning}")))
        try:
            self.back_up_directory(age)
        except (OSError, ValueError, sqlite3.Error) as error:
            failures.append(("directory", error))
        return failures

    def recover(self):
        """Rebuild an empty data folder from the newest backups. Returns a sentence for each thing not brought back."""
        with closing(self.directory()) as db:
            if db.execute("SELECT 1 FROM users UNION ALL SELECT 1 FROM companies").fetchone():
                raise ValueError("The data folder already has accounts. Recovery only fills an empty one.")
        copies = sorted((self.backup_dir / "directory").glob("*.sqlite3"))
        if not copies:
            raise ValueError("The backup folder has no sign-in directory backup.")
        # An older list could let in someone who was removed since, so using one is left to a person.
        if not readable(copies[-1], check_directory):
            raise ValueError(f"The newest list of people and companies, directory/{copies[-1].name} in the backup folder, is damaged, "
                             "so nothing was recovered. To use the one before it, move that file somewhere else and retry. "
                             "Then check who has access, because later changes to people and companies will be missing.")
        with closing(sqlite3.connect(copies[-1])) as db:
            companies = db.execute("SELECT id,name FROM companies").fetchall()
        problems = []
        for company, name in companies:
            problems += self.recover_books(company, name)
        report = self.root / REPORT
        if problems:
            report.write_text("\n".join(problems) + "\n", encoding="utf-8")
            os.chmod(report, 0o600)
        else:
            report.unlink(missing_ok=True)
        # Last, so an interrupted recovery can simply be run again.
        self.copy_verified(copies[-1], self.root / "directory.sqlite3", check_directory)
        return problems

    def recover_books(self, company, name):
        """Bring back one company from its newest readable backup. Returns what is missing."""
        backups = self.backups(company)
        if not backups:
            return [f"{name}: no backup was found, so its books will start empty."]
        folder, live = self.backup_dir / company, self.books_dir / f"{company}.sqlite3"
        chosen = next((b for b in backups if readable(folder / b["name"], verify)), None)
        if not chosen:
            return [f"{name}: every backup in {company} is damaged, so its books will start empty."]
        problems = []
        if chosen != backups[0]:
            problems.append(f"{name}: the newest backup, {company}/{backups[0]['name']}, is damaged, so the books are as they were on "
                            f"{chosen['at']} UTC. Anything entered after that is missing.")
        lost = self.copy_books(folder / chosen["name"], live, folder / "files", receipts.folder(live), repair_live=True)
        self.warn(company, [file | dict(target=(folder / "files" / file["hash"]).exists()) for file in lost])
        return problems + [f"{name}: {file['name']}, attached to {file['kind']} {file['number']}, is missing or damaged in the backup folder "
                           f"({company}/files/{file['hash']})." for file in lost]

    def back_up_directory(self, age):
        folder = private_dir(self.backup_dir / "directory")
        files = sorted(folder.glob("*.sqlite3"), reverse=True)
        if files and time.time() - files[0].stat().st_mtime < age:
            return
        name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f") + "Z.sqlite3"
        self.copy_verified(self.root / "directory.sqlite3", folder / name, check_directory)
        for old in files[34:]:
            old.unlink()
