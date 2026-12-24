"""Film one sale in Ledger, from the invoice to the reports, for docs/images/app/sale.webp.

    python tools/film.py

It clicks through the real pages on the made-up books from demo.py, and adds the pointer and the words at the bottom afterwards.
Run it after changing how those pages look, and watch the result before committing it. It needs what shoot.py needs.
"""
import io
import socket
import sys
import tempfile
from pathlib import Path
from threading import Thread

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright
from waitress import create_server

import demo
import shoot
from overview import fonts

WIDTH, HEIGHT, BAND, SCALE = 1280, 840, 76, 1.25
STEPS = 5
WORDS = """<body style="margin:0;font-family:Inter;color:#fff;background:linear-gradient(100deg,#0a2629,#0e3536 55%,#0d4438);height:76px">
<div style="height:76px;padding:0 30px;display:flex;align-items:center;gap:16px;white-space:nowrap">
<span style="display:grid;place-items:center;width:38px;height:38px;border-radius:50%;background:#9de3c3;color:#0b3a30;font-size:19px;font-weight:700">{mark}</span>
<b style="font-size:23px;font-weight:700;letter-spacing:-.5px">{title}</b><span style="font-size:18px;color:#c4e3d7">{text}</span>
<span style="margin-left:auto;display:flex;gap:7px">{dots}</span></div></body>"""
MARK = '<svg width="22" height="22" viewBox="6 5 17 18"><path d="M8 7v14h13M13 7v9h8" fill="none" stroke="#0b3a30" stroke-width="2.7"/></svg>'
POINTER = """<body style="margin:0"><svg width="34" height="40" viewBox="-3 -3 34 40"><path d="M0 0v24.5l5.6-5.2 3.7 8.8 4.3-1.8-3.7-8.7h7.6z"
fill="#0b1c1e" stroke="#fff" stroke-width="2" stroke-linejoin="round" style="filter:drop-shadow(0 1.5px 1.5px rgba(0,0,0,.4))"/></svg></body>"""


class Film:
    """Stills of a page with a pointer drawn on them, and how long each one stays."""

    def __init__(self, browser, page):
        self.browser, self.page, self.frames, self.at = browser, page, [], (1130, 700)
        self.pointer = self.drawn(POINTER, 34, 40)
        self.look()

    def drawn(self, html, width, height):
        page = self.browser.new_page(viewport=dict(width=width, height=height), device_scale_factor=SCALE)
        page.set_content(f"<!doctype html><meta charset='utf-8'>{fonts()}{html}")
        page.evaluate("document.fonts.ready")
        picture = Image.open(io.BytesIO(page.screenshot(omit_background=True))).convert("RGBA")
        page.close()
        return picture

    def say(self, step, title, text):
        dots = "".join(f'<i style="width:{22 if n == step else 9}px;height:9px;border-radius:9px;background:{"#9de3c3" if n <= step else "#39615d"}"></i>' for n in range(1, STEPS + 1))
        self.words = self.drawn(WORDS.format(mark=step or MARK, title=title, text=text, dots=dots), WIDTH, BAND).convert("RGB")
        self.hold(600)

    def look(self):
        """See what the page shows now."""
        self.still = Image.open(io.BytesIO(self.page.screenshot())).convert("RGB")

    def hold(self, time, ring=0):
        frame = Image.new("RGB", (round(WIDTH * SCALE), round((HEIGHT + BAND) * SCALE)))
        frame.paste(self.still)
        frame.paste(self.words, (0, round(HEIGHT * SCALE)))
        x, y = (round(n * SCALE) for n in self.at)
        if ring:
            reach = round(30 * SCALE)
            spot = Image.new("RGBA", (reach * 6, reach * 6))
            far = reach * 3 * ring
            ImageDraw.Draw(spot).ellipse((reach * 3 - far, reach * 3 - far, reach * 3 + far, reach * 3 + far), fill=(22, 163, 122, round(150 * (1.05 - ring))))
            spot = spot.resize((reach * 2, reach * 2), Image.LANCZOS)
            frame.paste(spot, (x - reach, y - reach), spot)
        frame.paste(self.pointer, (x - round(3 * SCALE), y - round(3 * SCALE)), self.pointer)
        self.frames.append((frame, time))

    def move(self, x, y, steps=9, live=False):
        """Glide to a place. A live move lets the page follow the pointer all the way."""
        (a, b), n = self.at, 0
        for n in range(1, steps + 1):
            part = n / steps
            part = part * part * (3 - 2 * part)
            self.at = (a + (x - a) * part, b + (y - b) * part)
            if live:
                self.page.mouse.move(*self.at)
                self.look()
            self.hold(45)
        self.page.mouse.move(x, y)

    def reach(self, what, side=.5):
        """Glide to something, and show a press on it."""
        what = self.page.locator(what).first if isinstance(what, str) else what
        box = what.bounding_box()
        self.move(box["x"] + box["width"] * side, box["y"] + box["height"] / 2)
        self.look()
        for ring in (.3, .6, .9):
            self.hold(40, ring)
        return what

    def click(self, what, then=350, side=.5):
        self.reach(what, side)
        self.page.mouse.click(*self.at)
        self.page.wait_for_timeout(300)
        self.look()
        self.hold(then)

    def open(self, name, then=350):
        self.click(f'nav [data-page="{shoot.PAGES[name]}"]', then)

    def write(self, what, text):
        self.click(what, 60, .3)
        for n in range(0, len(text), 3):
            self.page.keyboard.type(text[n:n + 3])
            self.look()
            self.hold(55)

    def choose(self, what, value):
        """An open list isn't part of the page, so a still can't show it. The choice just appears."""
        self.reach(what).select_option(value)
        self.look()
        self.hold(350)

    def lay(self, paper, time):
        """Lay a sheet of paper over the page for a while."""
        page, left = self.still, round((WIDTH * SCALE - paper.width) / 2)
        for part in (.35, .7, .92, 1):
            shade = Image.blend(page, Image.new("RGB", page.size, "#0b2b2e"), .55 * part)
            shade.paste(paper, (left, round(10 * SCALE + (1 - part) * 170 * SCALE)), paper)
            self.still = shade
            self.hold(45)
        self.frames[-1] = (self.frames[-1][0], time)
        self.still = page


def sale(film, folder):
    page = film.page
    film.say(0, "One sale, start to finish", "in Ledger, with made-up books")
    film.hold(1500)

    film.say(1, "Write the invoice.", "What you've sold before fills in its own price.")
    film.open("Invoices")
    film.click('button:text-is("+ New invoice")')
    film.write("dialog[open] [name=party]", "Willow Creek Clinic")
    film.write("dialog[open] [name=number]", shoot.next_number(page))
    film.write("#items .docItem input", "Built-in bookcases")
    page.keyboard.press("Tab")
    film.look()
    film.hold(700)
    film.choose("#taxRate", "1")
    film.click('dialog[open] button:text-is("Post invoice")', 900)

    film.say(2, "Send it.", "A clean PDF, with your name and how to pay you.")
    film.click("[data-detail]", 700)
    number = int(page.locator("dialog[open] [data-pay]").first.get_attribute("data-pay"))
    paper = shoot.paper(page, "invoice-pdf", dict(document=number), folder)
    paper = shoot.frame(paper.resize((round(590 * SCALE), round(590 * SCALE * paper.height / paper.width)), Image.LANCZOS), SCALE, 4)
    film.click('dialog[open] button:text-is("↓ PDF")', 60)
    film.lay(paper, 2600)

    film.say(3, "Get paid.", "One payment can cover several invoices.")
    film.click('dialog[open] button:text-is("Record payment")', 600)
    film.choose("dialog[open] label:has-text('Deposit to') select", "1000")
    film.click('dialog[open] button:text-is("Record payment")', 1400)

    film.say(4, "Match the bank.", "Ledger suggests where each line belongs. You decide.")
    film.open("Reconcile", 700)
    film.click('[data-do="sort"]', 1000)
    lists = page.locator("dialog[open] .sortRow select")
    film.choose(lists.nth(1), "6700")
    film.choose(lists.nth(2), "6300")
    film.click("dialog[open] button.primary", 1900)

    film.say(5, "See where you stand.", "Point at a month. Click to see what's behind it.")
    film.open("Home", 900)
    chart = page.locator(".home .reader").first.bounding_box()
    film.move(chart["x"] + chart["width"] * .2, chart["y"] + chart["height"] * .55)
    film.move(chart["x"] + chart["width"] * .88, chart["y"] + chart["height"] * .5, 16, live=True)
    film.look()
    film.hold(1300)
    film.click(".home .reader", 2600, .88)


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        with socket.create_server(("127.0.0.1", 0)) as free:
            port = free.getsockname()[1]
        made = demo.Demo(Path(folder), port)
        shoot.two_step(made)
        server = create_server(made, host="127.0.0.1", port=port, threads=8, ident="")
        Thread(target=server.run, daemon=True).start()
        with sync_playwright() as play, play.chromium.launch(channel="chrome") as browser:
            page = shoot.new_page(browser, viewport=dict(width=WIDTH, height=HEIGHT), device_scale_factor=SCALE)
            page.set_default_timeout(8000)
            page.on("pageerror", lambda error: sys.exit(f"The page failed: {error}"))
            page.goto(f"http://127.0.0.1:{port}/demo")
            page.wait_for_selector(".home")
            page.wait_for_timeout(400)
            film = Film(browser, page)
            sale(film, folder)
    (first, *rest), times = zip(*film.frames)
    path = shoot.OUT / "sale.webp"
    # Only the first picture is whole. The others are the parts that changed, which keeps the film small.
    first.save(path, "WEBP", save_all=True, append_images=rest, duration=list(times), loop=0, quality=84, method=6, allow_mixed=True, kmin=9999, kmax=10000)
    print(f"{path.name}: {len(times)} frames, {sum(times) / 1000:.0f} seconds, {first.width} x {first.height}, {path.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
