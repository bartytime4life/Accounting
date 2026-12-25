"""Online edition: many people and companies behind one web address.

Settings come from the environment. See README for deployment.
"""
import json
import os
import re
import sqlite3
import sys
import threading
import traceback
import webbrowser
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from http.cookies import CookieError, SimpleCookie
from pathlib import Path

if __package__:
    from .central_backup import request_startup_backup
else:
    from central_backup import request_startup_backup
from urllib.parse import parse_qsl, urlsplit
from wsgiref.util import FileWrapper

if __package__:
    from . import app, connections, contacts, dataroot, importing, mailing, outbox, publishing, purchasing, receipts, sharing, shipping, tenancy, twostep
else:
    import app
    import connections
    import contacts
    import dataroot
    import importing
    import mailing
    import outbox
    import publishing
    import purchasing
    import receipts
    import sharing
    import shipping
    import tenancy
    import twostep

ROOT = Path(__file__).resolve().parent
STATUS = {200: "200 OK", 201: "201 Created", 303: "303 See Other", 400: "400 Bad Request", 401: "401 Unauthorized",
          403: "403 Forbidden", 404: "404 Not Found", 409: "409 Conflict", 413: "413 Content Too Large",
          429: "429 Too Many Requests", 500: "500 Internal Server Error", 503: "503 Service Unavailable"}
TYPES = {".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".svg": "image/svg+xml"}
COMPANY = re.compile(r"/c/([0-9a-f]{16})(/.*)?")
JSON = "application/json"


ROLE_NAMES = dict(owner="an owner", bookkeeper="a bookkeeper", accountant="an accountant with read-only access")


class Stop(Exception):
    def __init__(self, status, message, headers=()):
        self.reply = (message, status, JSON, headers)


class Online:
    """WSGI application."""

    def __init__(self, store, url="http://127.0.0.1:8766", open_signup=True, settings=lambda name: None, shared=None, mail=None):
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.netloc or parts.path.strip("/"):
            raise ValueError("LEDGER_URL must look like https://ledger.example.com")
        if parts.scheme == "http" and parts.hostname not in ("127.0.0.1", "localhost"):
            raise ValueError("LEDGER_URL must use https, except on this computer.")
        self.store, self.open_signup = store, open_signup
        self.mail = mail  # A mailing.Mailer, or None.
        self.shared = shared  # What Purchasing Manager publishes, or None.
        # What Shipping & Receiving and Production Demand Desk publish beside it.
        self.boxes = [outbox.Outbox(shared.folder.parent / name, shared.site, name) for name in ("shipping", "desk")] if shared else []
        self.publisher = shared and publishing.Publisher(shared.folder.parent / "ledger", shared.site)
        self.origin, self.host = f"{parts.scheme}://{parts.netloc}", parts.netloc
        self.secure = parts.scheme == "https"
        self.connections = connections.Connections(self.origin, settings)
        self.cookie = "__Host-ledger" if self.secure else "ledger"

    def __call__(self, env, start):
        try:
            data, status, kind, *extra = self.route(env)
        except Stop as stop:
            data, status, kind, *extra = stop.reply
        except tenancy.Denied:
            data, status, kind, extra = "Not found.", 404, JSON, []
        except tenancy.Throttled as error:
            data, status, kind, extra = str(error), 429, JSON, []
        except ValueError as error:
            data, status, kind, extra = str(error), 400, JSON, []
        except Exception:
            traceback.print_exc(file=env["wsgi.errors"])
            data, status, kind, extra = "Something went wrong. Reload and check before retrying.", 500, JSON, []
        stream = hasattr(data, "read")  # An export is a file, because it can be larger than memory.
        body = data if stream or isinstance(data, bytes) else json.dumps(data).encode()
        if kind == "text/html" and hasattr(self, "guard"):
            body = self.guard.page(body, env.get("HTTP_ACCEPT", ""))
        size = data.seek(0, 2) if stream else len(body)
        headers = [("Content-Type", kind if "/" in kind and not kind.startswith("text/") and kind != JSON
                    else kind + "; charset=utf-8"),
                   ("Content-Length", str(size)), ("Cache-Control", "no-store"),
                   ("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"),
                   ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "same-origin"),
                   *(extra[0] if extra else ())]
        if self.secure:
            headers.append(("Strict-Transport-Security", "max-age=31536000"))
        start(STATUS[status], headers)
        if stream:
            data.seek(0)
            return env.get("wsgi.file_wrapper", FileWrapper)(data, 65536)
        return [body]

    # Helpers

    def token(self, env):
        try:
            cookie = SimpleCookie(env.get("HTTP_COOKIE", "")).get(self.cookie)
        except CookieError:
            return None
        return cookie.value if cookie else None

    def set_cookie(self, token):
        age = tenancy.SESSION_SECONDS if token else 0
        return [("Set-Cookie", f"{self.cookie}={token}; Path=/; Max-Age={age}; HttpOnly; SameSite=Lax"
                 + ("; Secure" if self.secure else ""))]

    def body(self, env, limit=65536):
        try:
            size = int(env.get("CONTENT_LENGTH") or 0)
        except ValueError:
            size = 0
        if size > limit:
            raise Stop(413, "That request is too large.")
        try:
            return json.loads(env["wsgi.input"].read(size))
        except (ValueError, RecursionError):
            raise Stop(400, "Invalid request.") from None

    def file(self, name, extra=()):
        path = ROOT / name
        return path.read_bytes(), 200, TYPES[path.suffix], extra

    def sign_in_page(self):
        """The page for signing in, choosing a company and its settings."""
        page = (ROOT / "online.html").read_text(encoding="utf-8")
        return (page.replace("<html", '<html data-mail="on"', 1) if self.mail else page).encode(), 200, "text/html"

    def deliver(self, message, company=None):
        """Send an email. The limits stop one company using up the server's allowance."""
        try:
            self.store.limit(("mail", self.mail.daily, 86400), *([(f"mail:{company}", 50, 86400)] if company else []))
        except tenancy.Throttled:
            raise tenancy.Throttled("This is the most Ledger can email in a day. Try again tomorrow, or send it yourself.") from None
        self.mail.send(message)

    def forgot(self, email, address):
        """Email a reset link. The answer is the same whether or not the account exists, so this can't be used to find out."""
        if not self.mail:
            raise ValueError("Email isn't set up on this server. Ask whoever runs it for a reset link.")
        email = tenancy.clean_email(email)
        self.store.limit((f"forgot:{email}", 3, 86400), *([(f"forgot-from:{address}", 10, 3600)] if address else []))

        def work():  # Later, so the time this takes doesn't give the answer away either.
            try:
                link = f"{self.origin}/reset#{self.store.reset_token(email)}"
                self.deliver(mailing.reset(self.mail.sender, email, link))
            except tenancy.UnknownEmail:
                pass
            except Exception as error:
                print(f"A password reset email wasn't sent: {error}", file=sys.stderr, flush=True)
        self.later(work)

    @staticmethod
    def later(work):
        threading.Thread(target=work, daemon=True).start()

    # Routes

    def route(self, env):
        method, path = env["REQUEST_METHOD"], env.get("PATH_INFO") or "/"
        if path == "/healthz" and method == "GET":
            return True, 200, JSON
        if env.get("HTTP_HOST") != self.host:
            raise Stop(403, "Unknown address.")
        if path == "/icon.svg" and method == "GET":
            return self.file("icon.svg")
        if hasattr(self, "guard") and path.startswith("/_suite/") and env.get("HTTP_ORIGIN", self.origin) == self.origin:
            result = self.guard.control(path, method, env.get("HTTP_SEC_FETCH_SITE"),
                                        env.get("HTTP_X_SUITE_PAGE"))
            if result:
                return result
        if method == "POST":
            # Browsers always send Origin on POST, so another site cannot act for a signed-in person.
            if env.get("HTTP_ORIGIN") != self.origin or env.get("CONTENT_TYPE", "").split(";")[0].strip() != JSON:
                raise Stop(403, "Invalid request.")
        elif method != "GET":
            raise Stop(404, "Not found.")
        if method == "GET" and path in ("/style.css", "/online.css", "/online.js", "/help.css", "/help.js"):
            return self.file(path[1:])
        if method == "GET" and path == "/help":
            return self.file("help.html")
        if method == "GET" and path in ("/login", "/signup", "/invite", "/forgot", "/reset"):
            return self.sign_in_page()
        user = self.store.session_user(self.token(env))
        if method == "POST" and path.startswith("/auth/"):
            return self.auth(env, path[5:], user)
        if not user:
            page = COMPANY.fullmatch(path)
            if method == "GET" and (path == "/" or page and page[2] in (None, "/", "/settings") or path == "/connect/callback"):
                return b"", 303, "text/html", [("Location", "/login")]
            raise Stop(401, "Your session has ended. Sign in again.")
        if path == "/" and method == "GET":
            return self.sign_in_page()
        if path == "/me" and method == "GET":
            return dict(name=user["name"], email=user["email"], two_step=bool(user["two_step"]), companies=self.store.companies(user["id"])), 200, JSON
        if path == "/connect/callback" and method == "GET":
            query = dict(parse_qsl(env.get("QUERY_STRING", "")[:8192]))
            company, key = self.connections.finish(user["id"], query)
            return b"", 303, "text/html", [("Location", f"/c/{company}/#import={key}")]
        if path == "/companies" and method == "POST":
            data = self.fields(env, "name", "kind", "sells", "partners")
            return self.store.create_company(user, **data), 201, JSON
        match = COMPANY.fullmatch(path)
        if match:
            return self.company(env, method, match[1], match[2], user)
        raise Stop(404, "Not found.")

    def fields(self, env, *names):
        data = self.body(env)
        if not isinstance(data, dict):
            raise Stop(400, "Invalid request.")
        return {name: data.get(name) for name in names}

    def auth(self, env, path, user):
        store = self.store
        address = env.get("REMOTE_ADDR")
        # Without a trusted proxy setting, a local proxy makes everyone look like this computer.
        address = None if address in ("127.0.0.1", "::1") else address
        if path == "/login":
            data = self.fields(env, "email", "password", "code")
            key = store.login(data["email"], data["password"], address, data["code"])
            if key is None:
                return dict(code=True), 200, JSON
            return True, 200, JSON, self.set_cookie(store.start_session(key))
        if path == "/signup":
            data = self.fields(env, "email", "name", "password", "invite")
            if address:
                store.limit((f"signup:{address}", 20, 3600))
            key = store.register(data["email"], data["name"], data["password"], data["invite"], self.open_signup)
            return True, 201, JSON, self.set_cookie(store.start_session(key))
        if path == "/invitation":
            return dict(store.invite_details(self.fields(env, "token")["token"]), email=user and user["email"]), 200, JSON
        if path == "/forgot":
            self.forgot(self.fields(env, "email")["email"], address)
            return True, 200, JSON
        if path == "/reset":
            data = self.fields(env, "token", "password")
            store.reset_password(data["token"], data["password"])
            return True, 200, JSON
        if not user:
            raise Stop(401, "Sign in first.")
        if path == "/logout":
            store.end_session(self.token(env))
            return True, 200, JSON, self.set_cookie("")
        if path == "/accept":
            return store.accept(user, self.fields(env, "token")["token"]), 201, JSON
        if path == "/two-step/start":
            secret = store.start_two_step(user["id"], self.fields(env, "password")["password"])
            return dict(secret=secret, squares=twostep.squares(twostep.setup_link(secret, user["email"]))), 200, JSON
        if path == "/two-step/finish":
            codes = store.finish_two_step(user["id"], self.fields(env, "code")["code"])
            return codes, 200, JSON, self.set_cookie(store.start_session(user["id"]))
        if path == "/two-step/stop":
            data = self.fields(env, "password", "code")
            store.stop_two_step(user["id"], data["password"], data["code"])
            return True, 200, JSON
        if path == "/password":
            data = self.fields(env, "current", "password")
            store.change_password(user["id"], data["current"], data["password"])
            return True, 200, JSON, self.set_cookie(store.start_session(user["id"]))
        raise Stop(404, "Not found.")

    def company(self, env, method, key, path, user):
        store = self.store
        member = store.membership(user["id"], key)
        role = member["role"]
        if member["two_step"] and not user["two_step"]:
            if method == "GET" and path in (None, "/", "/settings"):
                return b"", 303, "text/html", [("Location", "/#two-step")]
            raise Stop(403, "This company requires two-step sign-in. Turn it on from All companies.")
        if method == "POST" and path == "/api/qwen":
            if env.get("HTTP_X_SUITE_QUESTION") != "1":
                raise Stop(403, "Invalid request.")
            if __package__:
                from .local_qwen import ask
            else:
                from local_qwen import ask
            result, status = ask(self.body(env, 16384))
            return result, status, JSON
        if method == "POST" and path == "/api/suite-drafts":
            if env.get("HTTP_X_SUITE_DRAFTS") != "1":
                raise Stop(403, "Invalid request.")
            if __package__:
                from .suite_drafts import ledger
            else:
                from suite_drafts import ledger
            data, status = ledger(self.body(env, 1048576), user["id"], key, role, user["email"])
            return data, status, JSON
        if method == "GET":
            if path is None:
                return b"", 303, "text/html", [("Location", f"/c/{key}/")]
            if path == "/":
                return self.books_page(member, user["id"])
            if path in ("/qwen.js", "/qwen.css", "/app.js", "/charts.js", "/pictures.js", "/bank.js", "/billing.js", "/aging.js", "/purchasing.js", "/shipping.js", "/repeating.js", "/estimating.js", "/receipts.js", "/home.js", "/jobs.js", "/budgets.js", "/opening.js", "/contacts.js", "/tax.js", "/importing.js", "/company.js"):
                return self.file(path[1:])
            if path == "/settings":
                return self.sign_in_page()
            if path.startswith("/receipts/"):
                with closing(store.books(key, user, path[:40])) as db:
                    found = receipts.read(db, path[10:])
                if not found:
                    raise Stop(404, "That file is not here.")
                return found[0], 200, found[1], [("Content-Disposition", found[2])]
            if path == "/books":
                with closing(store.books(key, user, path)) as db:
                    return app.snapshot(db), 200, JSON
            if path == "/purchasing":
                if not self.reads_orders(key):
                    raise Stop(404, "This company isn't connected to Purchasing Manager.")
                shared = self.shared.read()
                with closing(store.books(key, user, path)) as db:
                    return purchasing.orders(db, shared), 200, JSON
            if path == "/shipping":
                if not self.reads_shipments(key):
                    raise Stop(404, "This company isn't connected to Shipping & Receiving.")
                self.share_customers(key, user)
                shared = self.sent()
                with closing(store.books(key, user, path)) as db:
                    return shipping.shipments(db, shared), 200, JSON
            if path == "/settings/data":
                return dict(member, me=user["id"], **store.team(key),
                            purchasing=self.shared and dict(store.linked("purchasing", key), site=self.shared.site, error=next((e for e in map(self.publisher.errors.get, ("vendor_invoice", "payment", "budget", "books")) if e), None)),
                            shipping=self.shared and dict(store.linked("shipping", key), site=self.shared.site, error=self.publisher.errors.get("customer") or self.publisher.errors.get("books")),
                            backups=store.backups(key) if role == "owner" else [],
                            backup_error=store.backup_errors.get(key) if role == "owner" else None,
                            backup_warning=store.backup_warning(key) if role == "owner" else None), 200, JSON
            if path.startswith("/backups/") and role == "owner":
                name = path[9:]
                content = store.backup_path(key, name).read_bytes()
                store.note(key, user, "/backups/download", new=name)
                return content, 200, "application/octet-stream", [
                    ("Content-Disposition", f'attachment; filename="ledger-{name}"')]
            raise Stop(404, "Not found.")
        if path in app.ACTIONS:
            return self.action(env, key, path, user, role)
        if path == "/email":
            return self.email_customer(env, key, user, role)
        if path.startswith("/connect/"):
            return self.connect(env, key, path[9:], user, role)
        if path == "/history":
            return store.history(key, user, self.fields(env, "before")["before"]), 200, JSON
        if path not in ("/team/invite", "/team/email", "/team/cancel", "/team/role", "/team/remove", "/team/two-step",
                        "/backups/create", "/backups/restore", "/purchasing/connect", "/shipping/connect"):
            raise Stop(404, "Not found.")
        if role != "owner":
            raise Stop(403, "Only an owner can do that.")
        data = self.fields(env, "id", "role", "label", "to", "token", "name", "required", "on")
        if path in ("/team/cancel", "/team/role", "/team/remove") and (
                type(data["id"]) is not int or not 0 < data["id"] < 2**63):
            raise Stop(400, "Invalid request.")
        if path == "/team/invite":
            return f"{self.origin}/invite#{store.invite(key, user, data['role'], data['label'])}", 201, JSON
        if path == "/team/email":
            if not self.mail:
                raise ValueError("Email isn't set up on this server.")
            token, to = str(data["token"]), tenancy.clean_email(data["to"])
            found = store.invite_details(token)
            if found["id"] != key:
                raise ValueError("That invitation is for another company.")
            self.deliver(mailing.invitation(self.mail.sender, to, user["name"], found["company"], ROLE_NAMES[found["role"]], f"{self.origin}/invite#{token}"), key)
            store.note(key, user, path, new=to)
        elif path == "/team/cancel":
            store.cancel_invite(key, user, data["id"])
        elif path == "/team/role":
            if data["role"] is None:
                raise ValueError("Choose a role.")
            store.set_role(key, user, data["id"], data["role"])
        elif path == "/team/remove":
            store.set_role(key, user, data["id"], None)
        elif path == "/team/two-step":
            store.require_two_step(key, user, data["required"] is True)
        elif path == "/purchasing/connect":
            if not self.shared:
                raise ValueError("This Ledger has no folder shared with Purchasing Manager.")
            store.connect_app("purchasing", key, user, data["on"] is True)
            self.share_bills(key, user)
            if not store.linked_company("purchasing"):
                self.publisher.share_books(dict(payables=None, inventory=None))  # Nothing will keep them current.
        elif path == "/shipping/connect":
            if not self.shared:
                raise ValueError("This Ledger has no folder shared with Shipping & Receiving.")
            store.connect_app("shipping", key, user, data["on"] is True)
            self.share_customers(key, user)
            if not store.linked_company("shipping"):
                self.publisher.share_books(dict(shipments=None))
        elif path == "/backups/create":
            name = store.back_up(key, "manual")
            store.note(key, user, path, new=name)
        else:
            name = store.restore(key, user, data["name"])
            self.share_bills(key, user)
            self.share_customers(key, user)
            return name, 200, JSON
        return True, 200, JSON

    def reads_orders(self, key):
        return bool(self.shared) and self.store.linked("purchasing", key)["connected"]

    # Shipping & Receiving sends to Ledger's customers, and Ledger invoices what it sent.

    def reads_shipments(self, key):
        return bool(self.shared) and self.store.linked("shipping", key)["connected"]

    def sent(self):
        shipments, sales = (box.read() for box in self.boxes)
        problems = shipments["problems"] + sales["problems"]
        if self.publisher.errors.get("customer"):
            problems.append(self.publisher.errors["customer"])
        return dict(records={**shipments["records"], **sales["records"]}, shipping_problems=shipments["problems"], problems=problems)

    def share_bills(self, key=None, user=None):
        """Tell the other apps about bills, payments and budgets that changed. Runs after each action, and every minute for new deliveries."""
        key = key or self.store.linked_company("purchasing")
        if not key or not self.reads_orders(key):
            return
        who, by = user or dict(id=0, name="Ledger", email="automatic"), f"u-{user['id']}" if user else "ledger"
        try:
            with self.store.lock(key), closing(self.store.books(key, who, "/publish")) as db:
                self.publisher.share(publishing.bills(db, key, self.shared.read()), publishing.payments(db, key), by)
                self.publisher.share_budgets(publishing.budgets(db, key), by)
                self.publisher.share_books(publishing.totals(db))
        except (OSError, ValueError, sqlite3.Error) as error:  # Never fails the action that was just saved.
            self.publisher.errors["vendor_invoice"] = "The bills could not be read."
            print(f"Bills were not shared: {error}", file=sys.stderr, flush=True)

    def share_customers(self, key=None, user=None):
        """Tell the other apps about customers that changed, for the company connected to Shipping & Receiving."""
        key = key or self.store.linked_company("shipping")
        if not key or not self.reads_shipments(key):
            return
        who = user or dict(id=0, name="Ledger", email="automatic")
        try:
            with self.store.lock(key), closing(self.store.books(key, who, "/shipping/numbers")) as db:
                self.publisher.publish("customer", lambda last: sharing.customers(db, last), f"u-{user['id']}" if user else "ledger")
                self.publisher.share_books(publishing.invoiced(db, self.sent()))
        except (OSError, ValueError, sqlite3.Error) as error:  # Never fails the action that was just saved.
            self.publisher.errors["customer"] = "The customers could not be read."
            print(f"Customers were not shared: {error}", file=sys.stderr, flush=True)

    def connect(self, env, key, step, user, role):
        if role == "accountant":
            raise Stop(403, "Your access to this company is read-only.")
        if step == "options":
            return self.connections.options(), 200, JSON
        if step == "start":
            data = self.fields(env, "provider", "date", "home", "key")
            self.store.limit((f"connect:{user['id']}", 30, 3600))
            return self.connections.start(user["id"], key, data["provider"], data["date"], data["home"], data["key"]), 200, JSON
        if step == "read":
            data = self.fields(env, "id", "org")
            found = self.connections.read(user["id"], key, data["id"], data["org"])
            if "choose" in found:
                return found, 200, JSON
            # Reading can take a while, and access may have changed meanwhile.
            if self.store.membership(user["id"], key)["role"] == "accountant":
                raise Stop(403, "Your access to this company is read-only.")
            self.store.note(key, user, "/connect/read", new=found["source"])
            with closing(self.store.books(key, user, "/connect/read")) as db:
                return importing.prepare(db, found), 200, JSON
        raise Stop(404, "Not found.")

    def action(self, env, key, path, user, role):
        data = self.body(env, app.body_limit(path))
        if path == "/pdf":
            return app.act(None, path, data)
        label = path
        if path == "/close" and isinstance(data, dict) and data.get("through") is None:
            label = "/close/reopen"
        if path == "/bank":
            step = data.get("action") if isinstance(data, dict) else None
            label = f"/bank/{step}" if isinstance(step, str) else path
        if path == "/repeats":
            step = data.get("action") if isinstance(data, dict) else None
            label = f"/repeats/{step}" if isinstance(step, str) else path
        if path == "/budgets" and isinstance(data, dict) and data.get("remove") is True:
            label = "/budgets/remove"
        if path == "/receipts" and isinstance(data, dict) and "remove" in data:
            label = "/receipts/remove"
        if path == "/opening" and isinstance(data, dict) and data.get("undo"):
            label = "/opening/undo"
        if label == "/export":
            self.store.note(key, user, label)
        if label in ("/bank/state", "/invoice-pdf", "/statement-pdf", "/estimate-pdf", "/export"):
            with closing(self.store.books(key, user, label)) as db:
                return app.act(db, path, data)

        def allow(role):
            if role == "accountant":
                raise Stop(403, "Your access to this company is read-only.")
            if path == "/close" and role != "owner":
                raise Stop(403, "Only an owner can close or reopen the books.")
        allow(role)
        with self.store.lock(key):
            # Access may have changed while this request waited for the books.
            allow(self.store.membership(user["id"], key)["role"])
            ordered = isinstance(data, dict) and (path == "/documents" and data.get("order") is not None
                                                  or path == "/payments" and data.get("existing") is None) and self.reads_orders(key)
            sent = isinstance(data, dict) and (path in ("/documents", "/shipments/close") and data.get("shipment") is not None
                                               or path == "/credits" and data.get("returned") is not None) and self.reads_shipments(key)
            with closing(self.store.books(key, user, label[:40])) as db:
                reply = app.act(db, path, data, self.shared.read() if ordered else self.sent() if sent else None)
            if reply[1] < 300:
                self.share_bills(key, user)
                self.share_customers(key, user)  # Any action can add or change one.
            return reply

    def email_customer(self, env, key, user, role):
        if role == "accountant":
            raise Stop(403, "Your access to this company is read-only.")
        if not self.mail:
            raise ValueError("Email isn't set up on this server.")
        path, data = "/email", self.fields(env, "kind", "item", "date", "to", "message", "request_id")
        to, note, token = tenancy.clean_email(data["to"]), contacts.optional(data, "message", 1000), app.field(data, "request_id", 64)
        with closing(self.store.books(key, user, path)) as db:
            if db.execute("SELECT 1 FROM emails WHERE request_id=?", (token,)).fetchone():
                return True, 200, JSON  # The browser is repeating a request that already worked.
            message = mailing.compose(self.mail.sender, to, note, **mailing.prepare(db, data, app.field))
        self.deliver(message, key)  # This can take a while, so it doesn't hold the books.
        with self.store.lock(key), closing(self.store.books(key, user, path)) as db, db:
            db.execute("INSERT INTO emails(kind,item,recipient,request_id) VALUES(?,?,?,?)", (data["kind"], data["item"], to, token))
        return True, 201, JSON

    def books_page(self, member, owner=None):
        # json.dumps quoting is not HTML quoting, so escape for the attribute.
        name = member["name"].replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        page = page.replace('<html lang="en">', f'<html lang="en" data-owner="{owner}" data-company="{name}" data-role="{member["role"]}"'
                            + (' data-orders="on"' if self.reads_orders(member["id"]) else "")
                            + (' data-shipments="on"' if self.reads_shipments(member["id"]) else "") + (' data-mail="on">' if self.mail else ">"), 1)
        page = page.replace('src="/', f'src="/c/{member["id"]}/')
        page = page.replace("</html>", f'<link rel="stylesheet" href="/online.css">\n'
                            f'<script defer src="/c/{member["id"]}/company.js"></script>\n</html>')
        return page.encode(), 200, "text/html"


def back_up_forever(store, stop, every=900):
    while True:
        for company, error in store.back_up_due():
            print(f"Backup problem for {company}: {error}", file=sys.stderr, flush=True)
        if stop.wait(every):
            return


def storage(setting, default=ROOT.parent / "data" / "online"):
    """The data and backup folders. LEDGER_DATA and LEDGER_BACKUPS win over a shared data root."""
    data, backups, root = setting("LEDGER_DATA"), setting("LEDGER_BACKUPS"), setting("LEDGER_DATA_ROOT")
    if root and not data:
        data, shared, _ = dataroot.locate(root, "ledger", "directory.sqlite3", default / "directory.sqlite3")
        backups = backups or shared
    return str(data or default), (str(backups) if backups else None)


def shared_files(setting):
    """What the other apps publish in the shared data root. None without one, or before it has a site.json."""
    root = setting("LEDGER_DATA_ROOT")
    try:
        site = root and dataroot.locate(root, "ledger", "directory.sqlite3")[2]
    except ValueError as error:
        if not setting("LEDGER_DATA"):
            raise
        site = print(f"Shared files are off. {error}", file=sys.stderr, flush=True)
    return outbox.Outbox(Path(root) / "outbox" / "purchasing", site["site"]) if site else None


def share_forever(online, stop, every=60):
    while True:
        online.share_bills()
        online.share_customers()
        if stop.wait(every):
            return


def running(port):
    """Whether Ledger already answers on this port."""
    try:
        with closing(HTTPConnection("127.0.0.1", port, timeout=2)) as link:
            link.request("GET", "/healthz")
            reply = link.getresponse()
            return reply.status == 200 and reply.read(5) == b"true"
    except (OSError, HTTPException):
        return False


def main():
    setting = os.environ.get
    port = int(setting("PORT", "8766"))
    # Launch.cmd passes this, so a second launch shows the Ledger that is already open.
    show = sys.argv[1:] == ["--open"]
    if show:
        del sys.argv[1:]
        if running(port):
            return webbrowser.open(setting("LEDGER_URL", f"http://127.0.0.1:{port}"))
    try:
        folders, shared, mail = storage(setting), shared_files(setting), mailing.configured(setting)
    except ValueError as error:
        sys.exit(str(error))
    store = tenancy.Store(*folders)
    url = setting("LEDGER_URL", f"http://127.0.0.1:{port}").rstrip("/")
    if len(sys.argv) == 3 and sys.argv[1] == "reset-password":
        print(f"One-time link, valid for one hour:\n{url}/reset#{store.reset_token(sys.argv[2])}")
        return
    if len(sys.argv) == 4 and sys.argv[1] == "add-user":
        print(f"Account created. One-time link to choose a password, valid for one hour:\n"
              f"{url}/reset#{store.add_user(sys.argv[2], sys.argv[3])}")
        return
    if len(sys.argv) == 3 and sys.argv[1] == "turn-off-two-step":
        store.turn_off_two_step(sys.argv[2])
        print("Two-step sign-in is off for that account, and it was signed out everywhere.")
        return
    if len(sys.argv) == 3 and sys.argv[1] == "connect-purchasing":
        print(f"{store.assign_app('purchasing', sys.argv[2])} now reads orders from Purchasing Manager.")
        return
    if len(sys.argv) == 3 and sys.argv[1] == "connect-shipping":
        print(f"{store.assign_app('shipping', sys.argv[2])} now shares its customers with Shipping & Receiving and reads its shipments.")
        return
    if len(sys.argv) == 3 and sys.argv[1] == "test-email":
        if not mail:
            sys.exit("Email isn't set up. Add the LEDGER_MAIL settings first.")
        mail.send(mailing.test(mail.sender, sys.argv[2]))
        print(f"Sent a test email to {sys.argv[2]}. If it doesn't arrive, check the spam folder.")
        return
    if len(sys.argv) == 2 and sys.argv[1] == "back-up":
        failures = store.back_up_due(age=0)
        for company, error in failures:
            print(f"Backup problem for {company}: {error}", file=sys.stderr)
        sys.exit("Some backups failed or are missing attached files." if failures else print("Everything that changed is backed up."))
    if len(sys.argv) == 2 and sys.argv[1] == "recover":
        if problems := store.recover():
            # Exits as a failure, so neither a person nor a script takes this for a complete recovery.
            sys.exit("RECOVERY IS NOT COMPLETE. Everything else is back, but these are not:\n\n- " + "\n- ".join(problems) +
                     f"\n\nThis list is saved as {store.root / tenancy.REPORT}. You can start Ledger. "
                     "The Backups part of docs/troubleshooting.md says how to put things right.")
        print("Recovered from the newest backups. Start Ledger and check each company.")
        return
    if len(sys.argv) > 1:
        sys.exit("Usage: online.py [add-user EMAIL NAME | reset-password EMAIL | turn-off-two-step EMAIL | connect-purchasing COMPANY | connect-shipping COMPANY | test-email ADDRESS | back-up | recover]")
    import logging
    from waitress import create_server
    logging.basicConfig()
    online = Online(store, url, setting("LEDGER_SIGNUP", "open") != "invite", setting, shared, mail)
    if __package__:
        from .suite_restart import Guard
    else:
        from suite_restart import Guard
    online.guard = Guard()
    stop = threading.Event()
    workers = [threading.Thread(target=back_up_forever, args=(store, stop), daemon=True)]
    if shared:
        workers.append(threading.Thread(target=share_forever, args=(online, stop), daemon=True))
    for worker in workers:
        worker.start()
    online.connections.start_cleaning()
    proxy = setting("LEDGER_PROXY")
    options = dict(trusted_proxy=proxy, trusted_proxy_headers={"x-forwarded-for"}) if proxy else {}
    print(f"Open {url}", flush=True)
    server = create_server(online, host=setting("LEDGER_HOST", "127.0.0.1"), port=port, threads=8, ident="",
          max_request_body_size=5 * 1024 * 1024, clear_untrusted_proxy_headers=True, **options)
    server.print_listen("Serving on http://{}:{}")
    request_startup_backup()
    if show:
        webbrowser.open(url)
    online.guard.serve_online(server, online, stop, workers)


if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        sys.exit(str(error))
