import smtplib
import unittest
from datetime import date
from unittest import mock

from src import app, mailing, starters
from tests.test_online import Browser, OnlineTest

TODAY = date.today().isoformat()
SETTINGS = dict(LEDGER_MAIL_HOST="smtp.example.com", LEDGER_MAIL_USER="u", LEDGER_MAIL_PASSWORD="p", LEDGER_MAIL_FROM="invoices@ledger.example.com")


class Settings(unittest.TestCase):
    def test_all_or_nothing(self):
        self.assertIsNone(mailing.configured({}.get))
        self.assertEqual(mailing.configured(SETTINGS.get).port, 587)
        self.assertEqual(mailing.configured(dict(SETTINGS, LEDGER_MAIL_PORT="465", LEDGER_MAIL_DAILY="9").get).daily, 9)
        for change, message in (dict(LEDGER_MAIL_FROM=""), "LEDGER_MAIL_FROM"), (dict(LEDGER_MAIL_FROM="me"), "address"), (dict(LEDGER_MAIL_PORT="x"), "whole"):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, message):
                mailing.configured(dict(SETTINGS, **change).get)


class Sending(unittest.TestCase):
    def send(self, **effects):
        self.server = mock.MagicMock()
        self.server.__enter__.return_value = self.server
        self.server.__exit__.return_value = False
        for name, effect in effects.items():
            getattr(self.server, name).side_effect = effect
        with mock.patch("smtplib.SMTP", return_value=self.server):
            mailing.configured(SETTINGS.get).send(mailing.test("a@b.com", "c@d.com"))

    def test_encrypts_before_signing_in(self):
        self.send()
        self.assertEqual([c[0] for c in self.server.method_calls], ["starttls", "login", "send_message"])
        with self.assertRaisesRegex(ValueError, "Nothing was sent"):
            self.send(starttls=smtplib.SMTPNotSupportedError())
        self.server.login.assert_not_called()

    def test_says_whether_it_was_sent(self):
        for effects, message in [(dict(login=smtplib.SMTPAuthenticationError(535, b"no")), "sign-in"),
                                 (dict(login=OSError()), "Nothing was sent"), (dict(send_message=TimeoutError()), "may or may not"),
                                 (dict(send_message=smtplib.SMTPRecipientsRefused({})), "refused that address"),
                                 (dict(send_message=smtplib.SMTPDataError(550, b"spam")), "550")]:
            with self.subTest(effects=effects), self.assertRaisesRegex(ValueError, message):
                self.send(**effects)
        self.send(__exit__=OSError())  # Sent, and only closing the connection failed.


class Emailing(OnlineTest):
    def setUp(self):
        super().setUp()
        self.sent = []
        self.site.mail = mailing.configured(SETTINGS.get)
        self.site.mail.send = self.sent.append
        self.assertEqual(self.owner.post(self.base + "/documents", kind="invoice", number="101", party="Birch", date="2026-01-02", due="2026-02-01", request_id="d",
                                         items=[dict(description="Work", code="4100", quantity="1", price="50")])[0], 201)
        self.key = self.books()["documents"][0]["id"]

    def books(self):
        return self.owner.get(self.base + "/books")[1]

    def details(self, **more):
        self.assertEqual(self.owner.post(self.base + "/letterhead", **dict(dict(name="Acme\r\nBcc: x@y.com", address="", email="me@acme.com", phone="", payment="Check"), **more))[0], 201)

    def email(self, browser=None, **more):
        return (browser or self.owner).post(self.base + "/email", **dict(dict(kind="invoice", item=self.key, to="Pat@Birch.com", message="Thanks!", request_id="e"), **more))

    def test_sends_the_invoice_once(self):
        self.details()
        self.assertEqual(self.email()[0], 201)
        self.assertEqual(self.email()[0], 200)
        [message] = self.sent
        self.assertEqual((message["To"], message["Subject"], message["Bcc"]), ("pat@birch.com", "Invoice 101 from Acme Bcc: x@y.com", None))
        self.assertIn("invoices@ledger.example.com", message["From"])
        self.assertIn("me@acme.com", message["Reply-To"])
        text = message.get_body().get_content()
        for part in ("Thanks!", "Balance due: $50.00 by February 1, 2026", "How to pay:\nCheck"):
            self.assertIn(part, text)
        [pdf] = message.iter_attachments()
        self.assertEqual((pdf.get_filename(), pdf.get_content()[:4]), ("Invoice 101.pdf", b"%PDF"))
        message.as_bytes()
        self.assertEqual([(e["kind"], e["item"], e["recipient"]) for e in self.books()["emails"]], [("invoice", self.key, "pat@birch.com")])
        self.assertIn("/email", [h["action"] for h in self.owner.post(self.base + "/history", before=None)[1]])

    def test_estimates_and_statements(self):
        self.details(name="Acme")
        self.owner.post(self.base + "/estimates", number="E1", party="Birch", date="2026-01-02", due="2026-03-01", items=[dict(description="Fence", code="4100", quantity="1", price="70")])
        contact = self.books()["documents"][0]["contact"]
        self.assertEqual(self.email(kind="estimate", item=1, request_id="1")[0], 201)
        self.assertEqual(self.email(kind="statement", item=contact, date=TODAY, request_id="2")[0], 201)
        self.assertEqual([m["Subject"] for m in self.sent], ["Estimate E1 from Acme", "Statement from Acme"])
        for message, part in zip(self.sent, ("Total: $70.00\n\nValid until March 1, 2026", "Balance due: $50.00 as of")):
            self.assertIn(part, message.get_body().get_content())
            self.assertEqual(next(message.iter_attachments()).get_content()[:4], b"%PDF")
        self.assertEqual([(e["kind"], e["item"]) for e in self.books()["emails"]], [("estimate", 1), ("statement", contact)])
        self.owner.post(self.base + "/estimates", id=1, declined=True)
        self.assertIn("declined", self.email(kind="estimate", item=1, request_id="3")[1])

    def test_books_from_the_first_version_keep_their_emails(self):
        db = app.connect(":memory:")
        self.addCleanup(db.close)
        app.initialize(db, *starters.build("sole", "both"))
        with db:
            db.execute("DROP TABLE emails")
            db.execute("CREATE TABLE emails(id INTEGER PRIMARY KEY, document INTEGER NOT NULL, recipient TEXT NOT NULL, sent TEXT NOT NULL, request_id TEXT NOT NULL UNIQUE)")
            db.execute("INSERT INTO emails VALUES(1,7,'a@b.com','2026-12-23 00:49:00','r')")
        app.initialize(db)
        app.initialize(db)
        self.assertEqual(app.snapshot(db)["emails"], [dict(id=1, kind="invoice", item=7, recipient="a@b.com", sent="2026-12-23 00:49:00")])

    def test_refusals_send_nothing(self):
        self.assertIn("Business details", self.email()[1])
        self.details(email="")
        self.assertIn("Business details", self.email()[1])
        self.details()
        for change in (dict(to="no"), dict(to="a@b.com\nBcc: c@d.com"), dict(to="a@b.com,c@d.com"), dict(to="é@b.com"), dict(to=None), dict(item=99), dict(item=None), dict(kind="x"), dict(kind=None), dict(kind="estimate"), dict(kind="statement", item=9, date=TODAY), dict(kind="statement", item=1, date="2020-01-01"),
                       dict(message="x" * 1001), dict(request_id="")):
            with self.subTest(change=change):
                self.assertEqual(self.email(**change)[0], 400)
        self.assertEqual(self.email(self.member("cpa@example.com", "accountant"))[0], 403)
        self.assertEqual(self.email(self.join("other@example.com"))[0], 404)
        self.owner.post(self.base + "/void", document=self.key, date="2026-01-03", request_id="v")
        self.assertIn("void", self.email()[1])
        self.site.mail = None
        self.assertIn("set up", self.email()[1])
        self.assertEqual((self.sent, self.books()["emails"]), ([], []))

    def test_a_failure_is_not_recorded_and_the_day_has_a_limit(self):
        self.details()
        with mock.patch.object(self.site.mail, "send", side_effect=ValueError("Nothing was sent.")):
            self.assertEqual(self.email(), (400, "Nothing was sent."))
        self.assertEqual(self.books()["emails"], [])
        self.site.mail.daily = 3
        self.assertEqual([self.email(request_id=str(i))[0] for i in range(3)], [201, 201, 429])

    def test_the_button_needs_email_set_up(self):
        self.assertIn(b' data-mail="on">', self.owner.get(self.base + "/")[1])
        self.site.mail = None
        self.assertNotIn(b"data-mail", self.owner.get(self.base + "/")[1])


class Accounts(OnlineTest):
    def setUp(self):
        super().setUp()
        self.sent = []
        self.site.mail = mailing.configured(SETTINGS.get)
        self.site.mail.send = self.sent.append
        self.site.later = lambda work: work()

    def link(self):
        self.assertEqual(len(self.sent), 1)
        [found] = [line for line in self.sent.pop().get_content().splitlines() if line.startswith("http")]
        return found

    def test_forgotten_password(self):
        visitor = Browser(self.site)
        self.assertIn(b'data-mail="on"', visitor.get("/forgot")[1])
        self.assertEqual(visitor.post("/auth/forgot", email="nobody@example.com"), (200, True))
        self.assertEqual(self.sent, [])
        self.assertEqual(visitor.post("/auth/forgot", email=" Owner@Example.com "), (200, True))
        self.assertEqual(self.sent[0]["To"], "owner@example.com")
        address, _, token = self.link().partition("#")
        self.assertEqual(address, "http://127.0.0.1:8766/reset")
        new = "another long password"
        self.assertEqual(visitor.post("/auth/reset", token=token, password=new)[0], 200)
        self.assertEqual(self.owner.get("/me")[0], 401)
        self.assertEqual(visitor.post("/auth/login", email="owner@example.com", password=new)[0], 200)
        self.assertEqual(visitor.post("/auth/reset", token=token, password=new)[0], 400)

    def test_reset_limits_and_failures_say_nothing(self):
        visitor = Browser(self.site)
        for email in ("owner@example.com", "nobody@example.com"):
            self.assertEqual([visitor.post("/auth/forgot", email=email)[0] for _ in range(4)], [200, 200, 200, 429])
        self.assertEqual(len(self.sent), 3)
        self.join("other@example.com")
        with mock.patch.object(self.site.mail, "send", side_effect=ValueError("down")), mock.patch("sys.stderr"):
            self.assertEqual(visitor.post("/auth/forgot", email="other@example.com"), (200, True))
        self.assertEqual(visitor.post("/auth/forgot", email="no")[0], 400)
        self.site.mail = None
        self.assertEqual(visitor.post("/auth/forgot", email="owner@example.com")[0], 400)
        self.assertNotIn(b"data-mail", visitor.get("/login")[1])

    def test_invitation(self):
        invite = lambda: self.owner.post(self.base + "/team/invite", label="cpa@example.com", role="accountant")[1].partition("#")[2]
        token = invite()
        send = lambda browser, base, **more: browser.post(base + "/team/email", **dict(dict(to="CPA@example.com", token=token), **more))
        self.assertEqual(send(self.owner, self.base)[0], 200)
        self.assertEqual((self.sent[0]["To"], self.sent[0]["Subject"]), ("cpa@example.com", 'owner invited you to Acme "&" <Co> on Ledger'))
        self.assertIn("read-only", self.sent[0].get_content())
        self.assertEqual(self.link().partition("#")[2], token)
        other = self.join("other@example.com")
        theirs = "/c/" + other.post("/companies", name="Else", kind="sole", sells="both")[1]
        self.assertIn("another company", send(other, theirs)[1])
        self.assertEqual(send(other, self.base)[0], 404)
        self.assertEqual(send(self.member("clerk@example.com", "bookkeeper"), self.base)[0], 403)
        for change in (dict(token="x"), dict(token=None), dict(to="no")):
            self.assertEqual(send(self.owner, self.base, **change)[0], 400)
        guest = self.join("cpa@example.com")
        self.assertEqual(guest.post("/auth/accept", token=token)[0], 201)
        self.assertEqual(send(self.owner, self.base)[0], 400)
        self.assertEqual(self.sent, [])


del OnlineTest
