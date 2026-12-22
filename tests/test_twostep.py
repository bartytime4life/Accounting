import base64
import time
import unittest
from unittest import mock

from src import online, twostep
from tests.test_online import PASSWORD, Browser, OnlineTest


class Codes(unittest.TestCase):
    def test_published_examples(self):
        secret = base64.b32encode(b"12345678901234567890").decode()  # RFC 6238, last six digits
        for now, code in ((59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")):
            self.assertEqual(twostep.code_at(secret, now // 30), code)
            self.assertEqual(twostep.matching_step(secret, code, now + 30, 0), now // 30)
            self.assertIsNone(twostep.matching_step(secret, code, now + 61, 0))
            self.assertIsNone(twostep.matching_step(secret, code, now, now // 30))

    def test_qr_code(self):
        rows = twostep.squares(twostep.setup_link(twostep.new_secret(), "someone@example.com"))
        self.assertEqual({len(r) for r in rows}, {len(rows)})
        self.assertTrue(rows[0].startswith("11111110"))


class TwoStep(OnlineTest):
    def setUp(self):
        super().setUp()
        self.now = time.time()
        clock = mock.patch("time.time", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)

    def code(self, secret):
        self.now += 30  # Each code works once, so move to the next one.
        return twostep.code_at(secret, int(self.now) // 30)

    def turn_on(self, browser):
        self.assertEqual(browser.post("/auth/two-step/start", password="wrong")[0], 400)
        secret = browser.post("/auth/two-step/start", password=PASSWORD)[1]["secret"]
        self.assertEqual(browser.post("/auth/two-step/finish", code="000000x")[0], 400)
        return secret, browser.post("/auth/two-step/finish", code=self.code(secret))[1]

    def sign_in(self, email="owner@example.com", **more):
        browser = Browser(self.site)
        return browser, browser.post("/auth/login", email=email, password=PASSWORD, **more)

    def test_sign_in_needs_a_code(self):
        other, _ = self.sign_in()
        secret, codes = self.turn_on(self.owner)
        self.assertEqual((self.owner.get("/me")[1]["two_step"], other.get("/me")[0]), (True, 401))
        browser, result = self.sign_in()
        self.assertEqual((result, browser.cookie), ((200, {"code": True}), ""))
        self.assertEqual(self.sign_in(code="123")[1][0], 400)
        code = self.code(secret)
        self.assertEqual(self.sign_in(code=code[:3] + " " + code[3:])[0].get("/me")[0], 200)
        self.assertEqual(self.sign_in(code=code)[1][0], 400)
        self.assertEqual(self.sign_in(code=codes[0].lower())[0].get("/me")[0], 200)
        self.assertEqual(self.sign_in(code=codes[0])[1][0], 400)
        raw = (self.root / "directory.sqlite3").read_bytes()
        self.assertNotIn(twostep.clean(codes[1]).encode(), raw)

    def test_wrong_password_never_mentions_codes(self):
        self.turn_on(self.owner)
        browser = Browser(self.site)
        self.assertEqual(browser.post("/auth/login", email="owner@example.com", password="nope", code="1"),
                         (400, "Email or password is incorrect."))

    def test_code_guessing_is_limited_across_addresses(self):
        secret, _ = self.turn_on(self.owner)
        statuses = []
        for i in range(11):
            env = dict(REMOTE_ADDR=f"10.0.0.{i}")
            statuses.append(Browser(self.site).send("POST", "/auth/login", dict(
                email="owner@example.com", password=PASSWORD, code="000000x"), **env)[0])
        self.assertEqual(statuses, [400] * 10 + [429])
        self.assertEqual(self.sign_in(code=self.code(secret))[1][0], 429)

    def test_turning_off(self):
        secret, _ = self.turn_on(self.owner)
        self.assertEqual(self.owner.post("/auth/two-step/start", password=PASSWORD)[0], 400)
        self.assertEqual(self.owner.post("/auth/two-step/stop", password=PASSWORD, code="1")[0], 400)
        self.assertEqual(self.owner.post("/auth/two-step/stop", password=PASSWORD, code=self.code(secret))[0], 200)
        self.assertEqual(self.sign_in()[0].get("/me")[0], 200)

    def test_password_reset_keeps_it_and_operator_can_clear_it(self):
        self.turn_on(self.owner)
        self.store.reset_password(self.store.reset_token("owner@example.com"), PASSWORD)
        self.assertEqual(self.sign_in()[1], (200, {"code": True}))
        self.store.turn_off_two_step("owner@example.com")
        self.assertEqual(self.sign_in()[0].get("/me")[0], 200)

    def test_company_can_require_it(self):
        clerk = self.member("clerk@example.com", "bookkeeper")
        rule = self.base + "/team/two-step"
        self.assertEqual(self.owner.post(rule, required=True)[0], 400)
        self.assertEqual(clerk.post(rule, required=True)[0], 403)
        self.turn_on(self.owner)
        self.assertEqual(self.owner.post(rule, required=True)[0], 200)
        self.assertEqual(clerk.get(self.base + "/")[0], 303)
        self.assertEqual(clerk.headers["Location"], "/#two-step")
        for path in ("/books", "/settings/data"):
            self.assertEqual(clerk.get(self.base + path)[0], 403)
        self.assertEqual(self.entry(clerk, "one")[0], 403)
        self.turn_on(clerk)
        self.assertEqual(self.entry(clerk, "one")[0], 201)
        self.assertEqual(self.history()[1]["action"], "/team/two-step")
