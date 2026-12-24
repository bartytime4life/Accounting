"""Exercise the real Ledger UI with temporary books and synthetic outbox files."""
import re
import shutil
import threading
from contextlib import ExitStack
from pathlib import Path
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from playwright.sync_api import expect, sync_playwright

from tests.test_online import PASSWORD
from tests.test_purchasing import FIXTURE, bill
from tests.test_shipping import Shipping, back, invoice, publish, return_credit, sale, shipment

PAYDAY = FIXTURE.parent / "payroll-journal.csv"


class TestServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class Quiet(WSGIRequestHandler):
    def log_message(self, *args):
        pass


def example(case, parts):
    case.connect()
    bike = shipment(qty=sum(parts))["record"]["lines"][0]
    helmet = dict(bike, line=2, item="HELMET", qty=4, description="Trail helmet", demand_signal="DS-0002")
    sent = shipment(lines=[bike, helmet], tracking="1Z" + "0123456789" * 5)
    publish(case.out, "desk", "demand_signal", sale(), sale("DS-0002", item="HELMET", price=1995))
    case.send_shipping(sent)
    for n, qty in enumerate(parts, 1):
        case.post("/documents", **invoice(qty, number=str(n), request_id=f"i{n}"))
    if len(parts) > 1:
        # A monetary credit exhausts invoice 1 without recording a physical return.
        case.post("/credits", **return_credit(2, "900", returned=None, request_id="adjustment"))
    arrival = back("AV-0001", 1)
    lines = arrival["record"]["lines"]
    lines.append(dict(lines[0], line=2, po_line=2, item="HELMET", description="Trail helmet", demand_signal="DS-0002"))
    case.send_shipping(sent, arrival)
    item, = case.shipments()
    assert (item["to_invoice"], item["to_credit"]) == (3, 1), item
    shutil.copytree(FIXTURE, case.out / "purchasing")
    case.post("/purchasing/connect", on=True)
    case.post("/documents", **bill((1, 60)))  # Only 50 arrived.


def check(browser, width, height):
    with ExitStack() as stack:
        case = Shipping()
        stack.callback(case.doCleanups)
        case.setUp()
        # Keep four bikes' worth outstanding in the single, split and multi-choice cases.
        parts = (2, 2, 2) if width in (320, 1440) else (2, 4) if width in (390, 1001) else (4,)
        example(case, parts)
        server = stack.enter_context(make_server("127.0.0.1", 0, case.site, server_class=TestServer, handler_class=Quiet))
        case.site.host = f"127.0.0.1:{server.server_port}"
        origin = case.site.origin = "http://" + case.site.host
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        stack.callback(worker.join)
        stack.callback(server.shutdown)
        context = browser.new_context(viewport=dict(width=width, height=height), is_mobile=width < 800, has_touch=width < 800)
        stack.callback(context.close)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(10000)

        def layout(name, selector):
            page.screenshot(path=Path("reports") / f"{width}-{name}.png", full_page=name == "shipments")
            for target in ("html", "#modal" if selector == "#modal" else ".billing", selector):
                client, content = page.locator(target).evaluate("e => [e.clientWidth, e.scrollWidth]")
                assert 0 < client <= width and content <= client + 1, (width, name, target, client, content)
            print(f"{width}x{height} {name} fits ({content}px of {client}px)", flush=True)
            if selector == "#billingDialog":
                submit = page.locator("#saveBill")
                submit.scroll_into_view_if_needed()
                expect(submit).to_be_in_viewport(ratio=1)
                if page.locator(selector).evaluate("e => e.scrollTop > 0"):
                    page.screenshot(path=Path("reports") / f"{width}-{name}-submit.png")

        def go(place):
            if width <= 640:
                page.locator("#menu").click()
            page.locator(f'nav [data-page="{place}"]').click()

        def post(path):
            with page.expect_response(lambda r: r.url == origin + case.base + path) as response:
                page.locator("#saveBill").click()
            assert response.value.status == 201, response.value.text()
            expect(page.locator("#billingDialog")).not_to_be_visible()

        page.goto(origin + "/login")
        page.locator("[name=email]").fill("owner@example.com")
        page.locator("[name=password]").fill(PASSWORD)
        page.get_by_role("button", name="Sign in", exact=True).click()
        page.wait_for_url(origin + "/")
        page.goto(origin + case.base + "/")
        expect(page.locator(".home")).to_be_visible()
        # On a phone the pages are behind one button, so the figures come first.
        if width <= 640:
            menu, pages = page.locator("#menu"), page.locator("nav")
            assert page.locator("header").bounding_box()["height"] < 80
            menu.click()
            for target in page.locator("header :is(button,a)").all():
                box = target.bounding_box()
                assert box["height"] >= 44 and 0 <= box["x"] and box["x"] + box["width"] <= width, (target.inner_text(), box)
            page.keyboard.press("Escape")
            expect(pages).to_be_hidden()
            expect(menu).to_be_focused()
            page.set_viewport_size(dict(width=height, height=width))
            expect(menu).to_be_visible()
            page.set_viewport_size(dict(width=width, height=height))
            go(11)
            expect(pages).to_be_hidden()
        # Every list fits the window, so no amount is cut off.
        for place in (0, 2, 9, 7, '[data-view="1"]', '[data-view="5"]', '[data-view="0"]'):
            go(place) if isinstance(place, int) else page.locator(place).click()
            expect(page.locator("#view tbody tr").first).to_be_visible()
            client, content = page.locator("#view .scroll").evaluate("e => [e.clientWidth, e.scrollWidth]")
            assert content <= client + 1, (width, place, client, content)
            # The assistant's button floats over the page. The end of a list can be scrolled clear of it.
            page.evaluate("scrollTo(0, document.documentElement.scrollHeight)")
            end, ask = page.locator("#view tbody tr").last.bounding_box(), page.locator("suite-qwen .launch").bounding_box()
            assert end["y"] + end["height"] <= ask["y"] or end["x"] + end["width"] <= ask["x"], (width, place, end, ask)
        # So does an open invoice, down to what is still owed.
        page.locator("[data-detail]").first.click()
        expect(page.locator(".sums div").last).to_contain_text(re.compile(r"^Balance\$[\d,]+\.\d\d$"))
        for box in page.locator("#billingDialog, #billingDialog .scroll").all():
            client, content = box.evaluate("e => [e.clientWidth, e.scrollWidth]")
            assert content <= client + 1, (width, "open invoice", client, content)
        page.locator("#dismissBill").click()
        if width == 1440:
            page.locator('[data-view="5"]').click()
            page.locator('#agingDate').fill("2099-12-31")
            expect(page.locator('#agingResults')).to_contain_text("Difference $0.00")
            expect(page.locator('#agingResults summary').first).to_be_visible()
            for ext, signature in [('PDF', b'%PDF'), ('CSV', b'\xef\xbb\xbfReport')]:
                with page.expect_download() as download:
                    page.locator('#aging' + ext).click()
                assert download.value.path().read_bytes().startswith(signature)
                assert download.value.suggested_filename.endswith('2099-12-31.' + ext.lower())
        page.locator('[data-view="4"]').click()
        expect(page.locator("#docList")).to_contain_text("3 to invoice · 1 to credit")
        layout("shipments", "#docList .scroll")
        actions = page.locator(".shipmentActions button")
        expect(actions).to_have_count(3)
        # A table can fit the viewport while buttons overlap the adjacent status cell.
        cell = page.locator("td:has(.shipmentActions)").bounding_box()
        for action in actions.all():
            rect = action.bounding_box()
            assert rect and rect["x"] >= 0 and rect["x"] + rect["width"] <= width + 1, rect
            assert rect["x"] >= cell["x"] - 1 and rect["x"] + rect["width"] <= cell["x"] + cell["width"] + 1, (rect, cell)
            if width <= 500:
                assert rect["height"] >= 44, rect

        page.locator("[data-close-shipment]").click()
        expect(page.locator("#billForm")).to_contain_text("3 to invoice · 1 to credit")
        layout("close", "#billingDialog")
        page.locator("#dismissBill").click()
        page.locator("[data-returned]").click()
        if len(parts) == 3:
            choices = page.locator(".returnChoices button")
            expect(choices).to_have_count(2)
            expect(choices.first).to_contain_text("Invoice 2")
            expect(choices.last).to_contain_text("Invoice 3")
            expect(page.locator("#saveBill")).to_have_count(0)
            layout("choose-invoice", ".returnChoices")
            choices.last.click()
        expect(page.locator("#billingDialog h2")).to_have_text(f"Credit invoice {len(parts)}")
        box = page.locator("#creditItems [type=checkbox]")
        box.uncheck()
        box.check()
        expect(page.locator("#creditItems [inputmode=decimal]")).to_have_value("450.00")
        expect(page.locator("#creditTotal")).to_contain_text("New balance $450.00" if parts[-1] == 2 else "New balance $1,350.00")
        layout("credit", "#billingDialog")
        post("/credits")
        books = page.request.get(origin + case.base + "/books")
        assert books.ok, books.status
        records = books.json()["return_credits"]
        assert [(r["document"], r["quantity"]) for r in records] == [(len(parts), 1)], records

        expect(page.locator("[data-returned]")).to_have_count(0)
        page.locator("[data-shipment]").click()
        expect(page.locator("#items .qty")).to_have_value("3")
        expect(page.locator("#items .orderNote")).to_contain_text("1 came back · 3 to invoice")
        expect(page.locator("#billTotal")).to_contain_text("$59.85")
        layout("invoice", "#billingDialog")
        post("/documents")
        expect(page.locator("#docList")).to_contain_text("No matching shipments.")
        expect(page.locator(".metrics")).to_contain_text("$1,409.85")
        go(8)
        expect(page.locator("#docList")).to_contain_text("Awaiting delivery")

        # A payroll file fills in the entry form. One payday posts only once.
        go(1)
        page.locator("#post").click()
        page.locator("#payroll summary").click()
        page.locator("#payroll input").set_input_files(FIXTURE.parent / "bank-example.csv")
        expect(page.locator("#error")).to_contain_text("journal file for Ledger")
        page.locator("#payroll input").set_input_files(PAYDAY)
        expect(page.locator("#payroll [role=status]")).to_contain_text("Check it against the payroll")
        expect(page.locator("#error")).to_be_empty()
        expect(page.locator("#lines .line")).to_have_count(5)
        expect(page.locator("#totals")).to_contain_text("Balanced")
        layout("payroll", "#modal")
        with page.expect_response(lambda r: r.url == origin + case.base + "/entries") as response:
            page.get_by_role("button", name="Post entry").click()
        assert response.value.status == 201, response.value.text()
        expect(page.locator("#view")).to_contain_text("Payroll 2026-01-05 to 2026-01-18")
        page.locator("#post").click()
        page.locator("#payroll summary").click()
        page.locator("#payroll input").set_input_files(PAYDAY)
        expect(page.locator("#error")).to_contain_text("already in the journal as entry #")
        assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as playwright:
        with playwright.chromium.launch(channel="chrome") as browser:
            for viewport in [(1440, 900), (1001, 900), (801, 900), (768, 1024), (390, 844), (320, 640)]:
                check(browser, *viewport)
