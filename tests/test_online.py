import io
import json
import os
import re
import socket
import sqlite3
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from waitress import create_server

from src import app, online, tenancy

URL = "http://127.0.0.1:8766"
PASSWORD = "correct horse battery"


def db_row(db):
    db.row_factory = sqlite3.Row
    return db


class Browser:
    def __init__(self, site):
        self.site, self.cookie = site, ""

    def send(self, method, path, data=None, **headers):
        body = b"" if data is None else json.dumps(data).encode()
        env = dict(REQUEST_METHOD=method, PATH_INFO=path, HTTP_HOST="127.0.0.1:8766", HTTP_COOKIE=self.cookie,
                   CONTENT_LENGTH=str(len(body)), REMOTE_ADDR="127.0.0.1", **{"wsgi.input": io.BytesIO(body),
                                                                              "wsgi.errors": io.StringIO()})
        if method == "POST":
            env.update(HTTP_ORIGIN=URL, CONTENT_TYPE="application/json")
        env.update(headers)
        seen = {}
        parts = self.site(env, lambda status, head: seen.update(status=int(status[:3]), headers=dict(head)))
        raw = b"".join(parts)
        if hasattr(parts, "close"):
            parts.close()
        self.headers = seen["headers"]
        if "Set-Cookie" in self.headers:
            self.cookie = self.headers["Set-Cookie"].split(";")[0]
        return seen["status"], json.loads(raw) if self.headers["Content-Type"].startswith("application/json") else raw

    def get(self, path):
        return self.send("GET", path)

    def post(self, path, **data):
        return self.send("POST", path, data)


class OnlineTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        fast = mock.patch.dict(tenancy.SCRYPT, n=2)
        fast.start()
        self.addCleanup(fast.stop)
        self.root = Path(temp.name)
        self.store = tenancy.Store(self.root)
        self.site = online.Online(self.store)
        self.owner = self.join("owner@example.com")
        self.company = self.owner.post("/companies", name='Acme "&" <Co>', kind="sole", sells="both")[1]
        self.base = f"/c/{self.company}"

    def join(self, email):
        browser = Browser(self.site)
        self.assertEqual(browser.post("/auth/signup", email=email, name=email[:5], password=PASSWORD)[0], 201)
        return browser

    def member(self, email, role):
        browser = self.join(email)
        link = self.owner.post(self.base + "/team/invite", label=email, role=role)[1]
        self.assertEqual(browser.post("/auth/accept", token=link.partition("#")[2]), (201, self.company))
        return browser

    def entry(self, browser, token, value="10", base=None):
        return browser.post((base or self.base) + "/entries", date="2026-01-02", description="Sale " + token,
                            request_id=token, lines=[dict(code="1000", debit=value, credit=""),
                                                     dict(code="4000", debit="", credit=value)])

    def entries(self):
        return [e["memo"] for e in self.owner.get(self.base + "/books")[1]["entries"]]

    def history(self, before=None):
        return self.owner.post(self.base + "/history", before=before)[1]

    def ids(self):
        return {m["email"]: m["id"] for m in self.owner.get(self.base + "/settings/data")[1]["members"]}


class SignIn(OnlineTest):
    def test_sessions(self):
        guest = Browser(self.site)
        self.assertEqual(guest.get("/")[0], 303)
        self.assertEqual(guest.get(self.base + "/books")[0], 401)
        self.assertEqual(guest.post("/auth/login", email="owner@example.com", password="wrong")[0], 400)
        self.assertEqual(guest.post("/auth/login", email="OWNER@example.com", password=PASSWORD)[0], 200)
        self.assertIn("HttpOnly", guest.headers["Set-Cookie"])
        self.assertEqual(guest.get("/me")[1]["companies"][0]["id"], self.company)
        old = guest.cookie
        guest.post("/auth/logout")
        guest.cookie = old
        self.assertEqual(guest.get("/me")[0], 401)
        with mock.patch("time.time", return_value=time.time() + tenancy.SESSION_SECONDS + 1):
            self.assertEqual(self.owner.get("/me")[0], 401)

    def test_pages_can_load_their_files(self):
        for browser, page in ((Browser(self.site), "/login"), (self.owner, self.base + "/")):
            files = re.findall(r'(?:src|href)="(/[^"]+\.\w+)"', browser.get(page)[1].decode())
            self.assertIn("/icon.svg", files)
            for file in files:
                with self.subTest(file):
                    self.assertEqual(browser.get(file)[0], 200)

    def test_secrets_are_hashed(self):
        raw = (self.root / "directory.sqlite3").read_bytes()
        self.assertNotIn(PASSWORD.encode(), raw)
        self.assertNotIn(self.owner.cookie.partition("=")[2].encode(), raw)

    def test_guessing_is_limited(self):
        guest = Browser(self.site)
        codes = [guest.post("/auth/login", email="owner@example.com", password="x")[0] for _ in range(11)]
        self.assertEqual(codes, [400] * 10 + [429])
        self.assertEqual(guest.post("/auth/login", email="owner@example.com", password=PASSWORD)[0], 429)

    def test_password_change_and_reset_end_other_sessions(self):
        other = Browser(self.site)
        other.post("/auth/login", email="owner@example.com", password=PASSWORD)
        self.assertEqual(self.owner.post("/auth/password", current="nope", password="another long one")[0], 400)
        self.assertEqual(self.owner.post("/auth/password", current=PASSWORD, password="another long one")[0], 200)
        self.assertEqual((other.get("/me")[0], self.owner.get("/me")[0]), (401, 200))
        token = self.store.reset_token("owner@example.com")
        self.assertEqual(other.post("/auth/reset", token=token, password="short")[0], 400)
        self.assertEqual(other.post("/auth/reset", token=token, password="third long password")[0], 200)
        self.assertEqual(other.post("/auth/reset", token=token, password="third long password")[0], 400)
        self.assertEqual(self.owner.get("/me")[0], 401)

    def test_other_sites_cannot_act(self):
        for headers in (dict(HTTP_ORIGIN="https://evil.example"), dict(HTTP_ORIGIN="null"), dict(CONTENT_TYPE="text/plain"),
                        dict(HTTP_HOST="evil.example")):
            with self.subTest(headers):
                self.assertEqual(self.owner.send("POST", "/companies", dict(name="X"), **headers)[0], 403)
        self.assertEqual(len(self.owner.get("/me")[1]["companies"]), 1)

    def test_invitation_only_signup(self):
        self.site.open_signup = False
        guest = Browser(self.site)
        form = dict(email="new@example.com", name="New", password=PASSWORD)
        self.assertEqual(guest.post("/auth/signup", **form)[0], 400)
        link = self.owner.post(self.base + "/team/invite", label="New", role="accountant")[1]
        self.assertEqual(guest.post("/auth/signup", invite=link.partition("#")[2], **form)[0], 201)

    def test_added_user_chooses_a_password(self):
        self.site.open_signup = False
        token = self.store.add_user("pilot@example.com", "Pilot")
        guest = Browser(self.site)
        self.assertEqual(guest.post("/auth/reset", token=token, password=PASSWORD)[0], 200)
        self.assertEqual(guest.post("/auth/login", email="pilot@example.com", password=PASSWORD)[0], 200)
        self.assertEqual(guest.get("/me")[1]["companies"], [])
        with self.assertRaises(ValueError):
            self.store.add_user("pilot@example.com", "Again")

    def test_public_address_needs_https(self):
        with self.assertRaises(ValueError):
            online.Online(self.store, "http://ledger.example.com")
        site = online.Online(self.store, "https://ledger.example.com")
        self.assertIn("; Secure", site.set_cookie("x")[0][1])


class Companies(OnlineTest):
    def test_books_are_separate(self):
        stranger = self.join("other@example.com")
        theirs = stranger.post("/companies", name="Other", kind="nonprofit", sells="both")[1]
        self.assertEqual(self.entry(self.owner, "one")[0], 201)
        self.assertEqual(self.entry(stranger, "two", base=f"/c/{theirs}")[0], 201)
        self.assertEqual(self.entries(), ["Sale one"])
        self.assertEqual([e["memo"] for e in stranger.get(f"/c/{theirs}/books")[1]["entries"]], ["Sale two"])
        for path in ("/", "/books", "/settings", "/settings/data", "/app.js", "/backups/x"):
            self.assertEqual(stranger.get(self.base + path)[0], 404, path)
        for path in ("/entries", "/bank", "/pdf", "/history", "/team/invite", "/backups/restore", "/documents"):
            self.assertEqual(stranger.post(self.base + path)[0], 404, path)
        self.assertEqual(stranger.get("/c/../../directory")[0], 404)

    def test_roles(self):
        clerk, viewer = self.member("clerk@example.com", "bookkeeper"), self.member("cpa@example.com", "accountant")
        self.assertEqual(self.entry(clerk, "one")[0], 201)
        before = self.owner.get(self.base + "/books")[1]
        self.assertEqual(viewer.get(self.base + "/books")[1], before)
        self.assertEqual(viewer.post(self.base + "/bank", code="1000", action="state")[0], 200)
        report = dict(title="Balance sheet", period="All dates", note="", headers=["Code", "Description", "Amount"],
                      rows=[dict(style="item", values=["1000", "Cash", "1.00"])])
        self.assertTrue(viewer.post(self.base + "/pdf", **report)[1].startswith(b"%PDF"))
        # Every action not listed here must be refused, including ones added later.
        for path in set(app.ACTIONS) - {"/pdf", "/invoice-pdf", "/statement-pdf", "/estimate-pdf", "/export"}:
            self.assertEqual(viewer.post(self.base + path, action="import")[0], 403, path)
        for browser in (clerk, viewer):
            for path in ("/team/invite", "/team/role", "/team/remove", "/team/cancel", "/backups/create", "/backups/restore"):
                self.assertEqual(browser.post(self.base + path, id=1, role="owner")[0], 403, path)
        self.assertEqual(self.owner.get(self.base + "/books")[1], before)

    def test_access_ends_immediately(self):
        clerk = self.member("clerk@example.com", "bookkeeper")
        ids = self.ids()
        self.owner.post(self.base + "/team/role", id=ids["clerk@example.com"], role="accountant")
        self.assertEqual(self.entry(clerk, "one")[0], 403)
        self.owner.post(self.base + "/team/remove", id=ids["clerk@example.com"])
        self.assertEqual(clerk.get(self.base + "/books")[0], 404)
        for path, role in (("/team/remove", None), ("/team/role", "bookkeeper")):
            self.assertEqual(self.owner.post(self.base + path, id=ids["owner@example.com"], role=role)[0], 400)

    def test_invitations(self):
        guest = self.join("guest@example.com")
        invite = lambda: self.owner.post(self.base + "/team/invite", label="G", role="bookkeeper")[1].partition("#")[2]
        used, cancelled, expired = invite(), invite(), invite()
        self.assertEqual(guest.post("/auth/accept", token=used)[0], 201)
        self.assertEqual(self.join("third@example.com").post("/auth/accept", token=used)[0], 400)
        for item in self.owner.get(self.base + "/settings/data")[1]["invites"][:1]:
            self.assertEqual(self.owner.post(self.base + "/team/cancel", id=item["id"])[0], 200)
        fourth = self.join("fourth@example.com")
        self.assertEqual(fourth.post("/auth/accept", token=cancelled)[0], 400)
        with mock.patch("src.tenancy.time.time", return_value=time.time() + tenancy.INVITE_SECONDS + 1):
            with self.assertRaises(ValueError):
                self.store.invite_details(expired)

    def test_page_names_company_safely(self):
        page = self.owner.get(self.base + "/")[1].decode()
        self.assertIn('data-company="Acme &quot;&amp;&quot; &lt;Co>" data-role="owner"', page)
        self.assertIn(f'src="{self.base}/company.js"', page)
        self.assertRegex(page, r'<div id="who"><span>[^<]*</span><div><a id="help"')  # company.js fills this in.
        for name in ("app", "charts", "pictures", "bank", "billing", "opening", "contacts", "tax", "company"):
            self.assertEqual(self.owner.get(f"{self.base}/{name}.js")[0], 200)
            self.assertIn(f'src="{self.base}/{name}.js"', page)


class Setup(OnlineTest):
    def test_company_type_chooses_accounts(self):
        self.assertEqual(self.owner.post("/companies", name="X", kind="other", sells="goods")[0], 400)
        self.assertEqual(len(self.owner.get("/me")[1]["companies"]), 1)
        key = self.owner.post("/companies", name="Pair", kind="partnership", sells="services", partners=["Ann", "Bo"])[1]
        names = [a["name"] for a in self.owner.get(f"/c/{key}/books")[1]["accounts"]]
        self.assertIn("Bo · Capital", names)
        self.assertEqual(self.owner.get(f"/c/{key}/settings/data")[1]["kind"], "partnership")

    def test_opening_balances_and_undo_are_in_history(self):
        request = dict(date="2025-12-31", request_id="o", offset="3000", documents=[],
                       lines=[dict(code="1000", debit="5", credit="")])
        self.assertEqual(self.owner.post(self.base + "/opening", **request)[0], 201)
        self.assertEqual(self.owner.post(self.base + "/opening", undo=True)[0], 201)
        undone, entered = self.history()[:2]
        self.assertEqual((undone["action"], entered["action"]), ("/opening/undo", "/opening"))
        self.assertIn("journal", {r["item"] for r in undone["rows"] if r["change"] == "DELETE"})

    def test_older_directory_is_upgraded(self):
        with closing(sqlite3.connect(self.root / "directory.sqlite3")) as db:
            db.execute("ALTER TABLE companies DROP COLUMN kind")
        again = tenancy.Store(self.root)
        self.assertIsNone(again.membership(1, self.company)["kind"])


class History(OnlineTest):
    def test_every_change_names_a_person(self):
        clerk = self.member("clerk@example.com", "bookkeeper")
        self.entry(clerk, "one")
        self.assertEqual(self.entry(clerk, "one")[0], 409)
        self.owner.post(self.base + "/flows", **{"2100": "Financing"})
        self.owner.post(self.base + "/flows", **{"2100": "Operating"})
        latest, flow, posted = self.history()[:3]
        self.assertEqual((posted["action"], posted["actor"]), ("/entries", "clerk <clerk@example.com>"))
        self.assertEqual(sorted(r["item"] for r in posted["rows"]), ["journal", "lines", "lines"])
        changed = {r["change"]: r for r in latest["rows"]}
        self.assertEqual(json.loads(changed["DELETE"]["old"])["role"], "Financing")
        self.assertEqual(json.loads(changed["INSERT"]["new"])["role"], "Operating")
        self.assertEqual(self.history(before=posted["id"])[0]["action"], "/team/join")

    def test_history_is_permanent_and_covers_every_table(self):
        with closing(sqlite3.connect(self.root / "books" / f"{self.company}.sqlite3")) as db:
            for sql in ("DELETE FROM audit", "UPDATE audit SET actor='x'"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("INSERT INTO accounts VALUES('7000','Unattributed','Expense')")
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            covered = {r[0] for r in db.execute("SELECT tbl_name FROM sqlite_master WHERE type='trigger' AND name GLOB 'audit_*_INSERT'")}
            self.assertEqual(tables - covered, {"audit", "sqlite_sequence"})

    def test_team_changes_are_recorded(self):
        self.member("clerk@example.com", "bookkeeper")
        self.owner.post(self.base + "/team/role", id=self.ids()["clerk@example.com"], role="accountant")
        self.assertEqual([g["action"] for g in self.history()], ["/team/role", "/team/join", "/team/invite", "/companies"])


class Backups(OnlineTest):
    def test_restore_keeps_history_and_current_copy(self):
        self.entry(self.owner, "one")
        self.assertEqual(self.owner.post(self.base + "/backups/create")[0], 200)
        name = self.owner.get(self.base + "/settings/data")[1]["backups"][0]["name"]
        self.entry(self.owner, "two")
        status, safety = self.owner.post(self.base + "/backups/restore", name=name)
        self.assertEqual((status, self.entries()), (200, ["Sale one"]))
        self.assertEqual([g["action"] for g in self.history()],
                         ["/backups/restore", "/entries", "/backups/create", "/entries", "/companies"])
        self.assertEqual(self.entry(self.owner, "three")[0], 201)
        self.assertEqual(self.owner.post(self.base + "/backups/restore", name=safety)[0], 200)
        self.assertEqual(self.entries(), ["Sale two", "Sale one"])
        self.assertEqual(self.history()[0]["action"], "/backups/restore")
        ids = [g["id"] for g in self.history()]
        self.assertEqual(len(ids), len(set(ids)))

    def test_download_opens_and_bad_names_are_refused(self):
        self.entry(self.owner, "one")
        self.owner.post(self.base + "/backups/create")
        name = self.owner.get(self.base + "/settings/data")[1]["backups"][0]["name"]
        raw = self.owner.get(f"{self.base}/backups/{name}")[1]
        (self.root / "copy.sqlite3").write_bytes(raw)
        with closing(sqlite3.connect(self.root / "copy.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM journal").fetchone()[0], 1)
        self.assertEqual(self.owner.get(self.base + "/backups/../../directory.sqlite3")[0], 400)
        self.assertEqual(self.owner.post(self.base + "/backups/restore", name="../x")[0], 400)

    def test_damaged_backup_leaves_books_alone(self):
        self.entry(self.owner, "one")
        name = self.store.back_up(self.company)
        path = self.root / "backups" / self.company / name
        path.write_bytes(path.read_bytes()[:5000] + b"\xff" * 20000)
        self.assertGreaterEqual(self.owner.post(self.base + "/backups/restore", name=name)[0], 400)
        self.assertEqual(self.entries(), ["Sale one"])
        self.assertFalse(list(self.root.glob("restore-*")))

    def test_backup_from_before_an_upgrade_keeps_all_history(self):
        self.entry(self.owner, "one")
        name = self.store.back_up(self.company)
        path = self.root / "backups" / self.company / name
        with closing(sqlite3.connect(path)) as db:  # Take the backup back to before contacts.
            for (trigger,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name GLOB 'audit_*'").fetchall():
                db.execute(f'DROP TRIGGER "{trigger}"')
            db.execute("DROP INDEX vendor_no")
            db.execute("ALTER TABLE documents DROP COLUMN contact")
            db.execute("INSERT INTO documents(id,kind,number,party,due,total) VALUES(1,'invoice','1','Cafe','2026-02-01',5)")
            db.commit()
            tenancy.install_audit(db_row(db))
        self.entry(self.owner, "two")
        self.assertEqual(self.owner.post(self.base + "/backups/restore", name=name)[0], 200)
        self.assertEqual(self.owner.get(self.base + "/books")[1]["contacts"][0]["name"], "Cafe")
        history = self.history()
        self.assertEqual([g["action"] for g in history], ["/backups/restore", "/upgrade", "/entries", "/entries", "/companies"])
        self.assertEqual(history[1]["actor"], "Ledger <automatic upgrade>")

    def test_restoring_the_oldest_safety_copy_keeps_it(self):
        self.entry(self.owner, "one")
        names = [self.store.back_up(self.company, "safety") for _ in range(20)]
        self.entry(self.owner, "two")
        self.assertEqual(self.owner.post(self.base + "/backups/restore", name=names[0])[0], 200)
        self.assertEqual(self.entries(), ["Sale one"])
        self.assertIn(names[0], {b["name"] for b in self.store.backups(self.company)})

    def test_event_during_restore_is_kept(self):
        self.entry(self.owner, "one")
        name = self.store.back_up(self.company)
        user = dict(id=1, name="Owner", email="owner@example.com")
        opened, copied, saved = threading.Event(), threading.Event(), threading.Event()
        books, write_note = self.store.books, self.store.write_note

        def slow_books(*args):
            db = books(*args)
            opened.set()
            copied.wait(0.5)  # Without the lock, the restore copies the history now.
            return db

        def during(db, old=None, new=None):
            if new == name:
                copied.set()
                saved.wait(0.5)
            write_note(db, old, new)

        def late_event():
            self.store.note(self.company, user, "/team/invite", new="late")
            saved.set()
        with mock.patch.object(self.store, "books", slow_books), mock.patch.object(self.store, "write_note", during):
            worker = threading.Thread(target=late_event)
            worker.start()
            opened.wait()
            self.store.restore(self.company, user, name)
            worker.join()
        self.assertIn("/team/invite", [g["action"] for g in self.history()])

    def test_daily_schedule(self):
        daily = lambda: [b for b in self.store.backups(self.company) if b["kind"] == "daily"]
        self.assertEqual(self.store.back_up_due(), [])
        self.assertEqual(self.store.back_up_due(), [])
        self.assertEqual(len(daily()), 1)
        folder = self.root / "backups" / self.company
        past = time.time() - 90000
        os.utime(folder / daily()[0]["name"], (past, past))
        self.store.back_up_due()
        self.assertEqual(len(daily()), 2)
        self.assertTrue(list((self.root / "backups" / "directory").glob("*.sqlite3")))

    def test_recover_onto_a_new_server(self):
        self.entry(self.owner, "one")
        self.store.back_up_due(age=0)
        with self.assertRaises(ValueError):
            self.store.recover()
        fresh = tenancy.Store(self.root / "new", self.root / "backups")
        self.assertEqual(fresh.recover(), [])
        browser = Browser(online.Online(fresh))
        self.assertEqual(browser.post("/auth/login", email="owner@example.com", password=PASSWORD)[0], 200)
        self.assertEqual([e["memo"] for e in browser.get(self.base + "/books")[1]["entries"]], ["Sale one"])

    def test_retention(self):
        folder = self.root / "backups" / self.company
        folder.mkdir()
        for month in range(1, 13):
            for day in range(1, 29):
                (folder / f"2025{month:02}{day:02}T000000000000Z-daily.sqlite3").touch()
        self.store.prune(self.company)
        kept = {b["name"][:8] for b in self.store.backups(self.company)}
        self.assertEqual(len(kept), 46)
        self.assertLessEqual({f"2025{m:02}01" for m in range(1, 13)}, kept)


class Opening(unittest.TestCase):
    def test_a_second_launch_shows_the_ledger_already_open(self):
        with TemporaryDirectory() as folder:
            server = create_server(online.Online(tenancy.Store(Path(folder) / "data", Path(folder) / "backups")),
                                   host="127.0.0.1", port=0)
            port = server.socket.getsockname()[1]
            self.addCleanup(server.close)
            threading.Thread(target=server.run, daemon=True).start()
            with mock.patch.object(online.sys, "argv", ["online.py", "--open"]), \
                    mock.patch.dict(os.environ, {"PORT": str(port), "LEDGER_URL": f"http://127.0.0.1:{port}"}), \
                    mock.patch.object(online.webbrowser, "open") as browser, mock.patch.object(online.tenancy, "Store") as store:
                online.main()
            browser.assert_called_once_with(f"http://127.0.0.1:{port}")
            store.assert_not_called()

    def test_nothing_is_open(self):
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            self.assertFalse(online.running(free.getsockname()[1]))


if __name__ == "__main__":
    unittest.main()
