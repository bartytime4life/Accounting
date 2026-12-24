"""Take the pictures of Ledger in docs/images/app, on the books of the made-up company in demo.py.

    python tools/shoot.py               all of them
    python tools/shoot.py home invoice  only these

Run it after changing how a page looks, and look at the results before committing them. It needs Google Chrome, pdftocairo from
Poppler, and two packages:

    python -m pip install playwright==1.62.0 pillow
"""
import base64
import io
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from threading import Thread

from PIL import Image, ImageDraw, ImageFilter
from playwright.sync_api import sync_playwright
from waitress import create_server

import demo
from pictures import draw
from src import twostep

OUT = draw.OUT / "app"
WIDTH, HEIGHT, SCALE = 1280, 860, 1.5
PAGES = {"Home": 11, "Chart of accounts": 0, "Journal": 1, "Trial balance": 2, "Balance sheet": 3, "Income statement": 4, "Cash flow": 5, "Reconcile": 6,
         "Invoices": 7, "Bills": 8, "Contacts": 9, "Sales tax": 10, "Budgets": 12}


def new_page(browser, assistant=False, **looks):
    """A page for Ledger. The assistant's button stays out of every picture but its own."""
    page = browser.new_page(**looks)
    if not assistant:
        page.route("**/qwen.js", lambda route: route.fulfill(content_type="text/javascript", body=""))
    return page


def go(page, name, tab=None, **choose):
    """Open one of Ledger's pages, then a tab on it, then set the lists named in choose."""
    if page.locator("#menu").is_visible():
        page.click("#menu")
    page.click(f'nav [data-page="{PAGES[name]}"]')
    if tab:
        page.click(f'main button:text-is("{tab}")')
    for key, value in choose.items():
        page.select_option(f"#{key}", value)


def reconcile(page):
    go(page, "Reconcile")
    page.wait_for_selector("#bankBody .metrics")


def sort(page):
    reconcile(page)
    page.click('[data-do="sort"]')
    page.wait_for_selector("dialog[open] .sortRow")


def next_number(page):
    """The number that follows the newest invoice."""
    return "INV-" + str(1 + page.evaluate("""async () => Math.max(...(await (await fetch('books')).json()).documents.map(d => Number(d.number.match(/^INV-(\\d+)$/)?.[1] || 0)))"""))


def new_invoice(page):
    go(page, "Invoices")
    page.click('button:text-is("+ New invoice")')
    page.fill("dialog[open] [name=party]", "Willow Creek Clinic")
    page.fill("dialog[open] [name=number]", next_number(page))
    page.select_option("dialog[open] [name=tax_rate]", index=1)
    page.click("#addItem")
    for row, (what, code, count, price) in enumerate((("Reception desk, white oak", "4000", "1", "6480.00"), ("Installation labor, hours", "4100", "8", "95.00"))):
        item = page.locator("#items .docItem").nth(row)
        item.locator("input").first.fill(what)
        item.locator("select").select_option(code)
        item.locator(".qty").fill(count)
        item.locator(".price").fill(price)
    page.locator("#items .docItem").nth(1).locator(".taxable").uncheck()
    page.locator("dialog[open] h2").click()


def invoice(page):
    """The newest invoice that is only partly paid."""
    go(page, "Invoices", docFilter="Partial")
    page.locator("[data-detail]").first.click()
    page.wait_for_selector("dialog[open] .sums")


def ask(page):
    """The assistant, with the lines of one order and a question about them."""
    go(page, "Bills", "Orders")
    page.locator("#docList tbody tr").nth(1).evaluate("row => getSelection().setBaseAndExtent(row, 0, row, 6)")  # Up to what was received.
    page.locator("suite-qwen .launch").click()
    page.locator("suite-qwen #question").fill("The order is for $2,060.00 and $1,630.00 has arrived. What should I check before I enter the bill?")


def settings(page):
    page.goto(page.url.split("#")[0] + "settings")
    page.wait_for_selector("#history .changes")


def moving_in(page):
    go(page, "Chart of accounts")
    page.click("#import")


def new_company(page):
    page.goto(page.url.split("/c/")[0])
    page.click(f"text={demo.EMPTY}")
    page.wait_for_selector(".home")


# Each picture: what to do first, and how much to zoom out so that the point of the page fits. They are all the same size, so they line up side by side.
SHOTS = {
    "home": (lambda p: go(p, "Home"), 1), "accounts": (lambda p: go(p, "Chart of accounts"), 1), "journal": (lambda p: go(p, "Journal"), 1),
    "trial": (lambda p: go(p, "Trial balance"), 1), "balance": (lambda p: go(p, "Balance sheet"), 1.05), "income": (lambda p: go(p, "Income statement"), 1.05),
    "months": (lambda p: go(p, "Income statement", columns="months"), 1.125), "by-job": (lambda p: go(p, "Income statement", columns="jobs"), 1),
    "cash": (lambda p: go(p, "Cash flow"), 1), "reconcile": (reconcile, 1), "sort": (sort, 1), "invoices": (lambda p: go(p, "Invoices", docFilter="Unpaid"), 1),
    "new-invoice": (new_invoice, 1.16), "invoice": (invoice, 1.2), "owes": (lambda p: go(p, "Invoices", "Who owes you"), 1), "estimates": (lambda p: go(p, "Invoices", "Estimates"), 1),
    "shipments": (lambda p: go(p, "Invoices", "Shipments"), 1.1), "bills": (lambda p: go(p, "Bills", docFilter="Unpaid"), 1),
    "orders": (lambda p: go(p, "Bills", "Orders"), 1.1), "ask": (ask, 1), "contacts": (lambda p: go(p, "Contacts"), 1), "jobs": (lambda p: go(p, "Contacts", "Jobs"), 1),
    "contractors": (lambda p: go(p, "Contacts", "1099 totals"), 1), "tax": (lambda p: go(p, "Sales tax"), 1.08), "budgets": (lambda p: go(p, "Budgets"), 1.05),
    "settings": (settings, 1.16), "import": (moving_in, 1), "start": (new_company, 1), "help": (lambda p: p.goto(p.url.split("/c/")[0] + "/help#bank"), 1)}


def phone(browser, port, steps):
    """What a phone shows, as a plain picture."""
    page = new_page(browser, viewport=dict(width=390, height=844), device_scale_factor=2, is_mobile=True, has_touch=True)
    page.goto(f"http://127.0.0.1:{port}/demo")
    page.wait_for_selector(".home")
    steps(page)
    picture = shoot(page)
    page.close()
    return picture


def phones(pictures):
    """Phones side by side, each with a dark rim."""
    framed = []
    for picture in pictures:
        rim = 16
        body = Image.new("RGB", (picture.width + 2 * rim, picture.height + 2 * rim), "#101f22")
        body.paste(picture, (rim, rim), rounded(picture.size, 72))
        framed.append(frame(body, scale=2, radius=44))
    whole = Image.new("RGBA", (sum(f.width for f in framed), framed[0].height))
    for n, one in enumerate(framed):
        whole.alpha_composite(one, (n * one.width, 0))
    return whole.resize((whole.width * 3 // 4, whole.height * 3 // 4), Image.LANCZOS)


def paper(page, path, body, folder):
    """The first page of a PDF that Ledger makes."""
    data = page.evaluate("""async ([path, body]) => Array.from(new Uint8Array(await (await fetch(path,
        {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)})).arrayBuffer()))""", [path, body])
    file = Path(folder) / "paper.pdf"
    file.write_bytes(bytes(data))
    subprocess.run(["pdftocairo", "-png", "-singlefile", "-r", "120", file, file.with_suffix("")], check=True)
    with Image.open(file.with_suffix(".png")) as picture:
        return picture.convert("RGB").crop((0, 0, picture.width, picture.height * 836 // 1000))  # As tall as the other pictures. The rest of the page is empty.


def papers(page, folder):
    """An invoice in front of a statement, as a customer gets them."""
    books = page.evaluate("async () => await (await fetch('books')).json()")
    owed = next(c for c in books["contacts"] if c["name"] == "Marlow Dental Group")["id"]
    invoice = max((d for d in books["documents"] if d["kind"] == "invoice" and d["contact"] == owed), key=lambda d: (len(d["items"]), d["id"]))["id"]
    front, back = (frame(paper(page, *what, folder), scale=1.5, radius=5) for what in (
        ("invoice-pdf", dict(document=invoice)), ("statement-pdf", dict(contact=owed, date=demo.demo_site.TODAY.isoformat()))))
    whole = Image.new("RGBA", (front.width + back.width * 7 // 10, front.height + 90))
    whole.alpha_composite(back, (whole.width - back.width, 0))
    whole.alpha_composite(front, (0, 90))
    return whole


def web(picture, kind="PNG"):
    """A picture as an address that a page can show without a file."""
    data = io.BytesIO()
    picture.save(data, kind)
    return f"data:image/{kind.lower()};base64,{base64.b64encode(data.getvalue()).decode()}"


def banner(browser, desk, small):
    """The banner twice: sharp for the README, and exactly the size GitHub asks for when a link is shared."""
    html = (Path(__file__).parent / "banner.html").read_text(encoding="utf-8").replace("{desk}", web(desk)).replace("{phone}", web(small))
    html = re.sub(r"\{([a-z0-9-]+)\}", lambda m: draw.icon(m[1]), html)
    for scale in (2, 1):
        page = browser.new_page(viewport=dict(width=1280, height=640), device_scale_factor=scale)
        page.set_content(html)
        page.evaluate("Promise.all([document.fonts.ready, ...[...document.images].map(i => i.decode())])")
        picture = shoot(page).convert("RGBA")
        page.close()
        if scale == 2:
            picture.putalpha(rounded(picture.size, 40))
            save(picture, "../banner", 88)
        else:
            picture.convert("RGB").save(draw.OUT / "social.jpg", quality=90, optimize=True)
            print(f"social.jpg: {(draw.OUT / 'social.jpg').stat().st_size // 1024} KB")


def two_step(made):
    """Turn on two-step sign-in for everyone. The demo leaves it off so that people can sign in to it."""
    for email, *_ in demo.PEOPLE:
        user = made.store.login(email, demo.PASSWORD)
        made.store.finish_two_step(user, twostep.code_at(made.store.start_two_step(user, demo.PASSWORD), int(time.time()) // 30))
    made.store.require_two_step(made.company, dict(id=made.owner, name=demo.PEOPLE[0][1], email=demo.PEOPLE[0][0], two_step=True), True)


def rounded(size, radius):
    """A mask with smooth round corners."""
    mask = Image.new("L", (size[0] * 2, size[1] * 2))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] * 2 - 1, size[1] * 2 - 1), radius * 2, fill=255)
    return mask.resize(size, Image.LANCZOS)


def frame(picture, scale=SCALE, radius=14, edge=(200, 215, 210)):
    """Round the corners and add a thin edge and a soft shadow, on a clear background that suits light and dark pages."""
    size, pad = picture.size, round(22 * scale)
    mask = rounded(size, round(radius * scale))
    picture = picture.convert("RGBA")
    ring = Image.new("RGBA", size, (*edge, 255))
    line = max(1, round(scale))
    inner = Image.new("L", size)
    inner.paste(rounded((size[0] - 2 * line, size[1] - 2 * line), round(radius * scale) - line), (line, line))
    ring.paste(picture, mask=inner)
    ring.putalpha(mask)
    whole = Image.new("RGBA", (size[0] + 2 * pad, size[1] + 2 * pad))
    shade = Image.new("L", whole.size)
    shade.paste(mask.point(lambda v: v * 34 // 100), (pad, pad + round(6 * scale)))
    whole.putalpha(shade.filter(ImageFilter.GaussianBlur(8 * scale)))
    whole.alpha_composite(ring, (pad, pad))
    return whole


def save(picture, name, quality=82):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.webp"
    picture.save(path, "WEBP", quality=quality, method=6)
    print(f"{path.name}: {picture.width} x {picture.height}, {path.stat().st_size // 1024} KB", flush=True)


def shoot(page):
    page.evaluate("document.activeElement?.blur()")
    page.mouse.move(0, 0)
    page.wait_for_timeout(350)
    return Image.open(io.BytesIO(page.screenshot()))


def main(names):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        with socket.create_server(("127.0.0.1", 0)) as free:
            port = free.getsockname()[1]
        made = demo.Demo(Path(folder), port)
        two_step(made)
        server = create_server(made, host="127.0.0.1", port=port, threads=8, ident="")
        Thread(target=server.run, daemon=True).start()
        with sync_playwright() as play, play.chromium.launch(channel="chrome") as browser:
            for name, (steps, zoom) in SHOTS.items():
                if names and name not in names:
                    continue
                page = new_page(browser, name == "ask", viewport=dict(width=round(WIDTH * zoom), height=round(HEIGHT * zoom)), device_scale_factor=SCALE / zoom)
                page.on("pageerror", lambda error: sys.exit(f"The page failed: {error}"))
                page.goto(f"http://127.0.0.1:{port}/demo")
                page.wait_for_selector(".home")
                steps(page)
                picture = shoot(page).crop((0, 0, round(WIDTH * SCALE) - 2, round(HEIGHT * SCALE) - 2))
                page.close()
                save(frame(picture), name)
            wanted = lambda name: not names or name in names
            if wanted("phones"):
                save(phones([phone(browser, port, steps) for steps in (
                    lambda p: go(p, "Home"), lambda p: go(p, "Invoices", "Who owes you"), lambda p: p.goto(f"http://127.0.0.1:{port}/help#bank"))]), "phones")
            if wanted("papers"):
                page = new_page(browser)
                page.goto(f"http://127.0.0.1:{port}/demo")
                page.wait_for_selector(".home")
                save(papers(page, folder), "papers")
                page.close()
            if wanted("banner"):
                page = new_page(browser, viewport=dict(width=WIDTH, height=1160), device_scale_factor=2)
                page.goto(f"http://127.0.0.1:{port}/demo")
                page.wait_for_selector(".home")
                banner(browser, shoot(page), phone(browser, port, lambda p: go(p, "Home")))


if __name__ == "__main__":
    main(sys.argv[1:])
