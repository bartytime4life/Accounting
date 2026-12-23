"""Draw the diagrams in docs/images from the HTML files in this folder, once for light pages and once for dark ones.

    python tools/pictures/draw.py              all of them
    python tools/pictures/draw.py suite month  only these

This needs Google Chrome, pdftocairo from Poppler, and two packages:

    python -m pip install playwright==1.62.0
    npm install --global svgo@4.1.0

Chrome lays out the page and prints it, so text becomes shapes and looks the same on a computer without the Inter font.
In the HTML, {truck} is an icon from icons.json, and a path with data-flow gets dots that move along it for a few seconds.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent.parent / "docs" / "images"
ICONS = json.loads((HERE / "icons.json").read_text(encoding="utf-8"))
WIDTH = 960
# The icons on the front page and the list of guides, each on its own tile.
TILES = ("house", "receipt-text", "landmark", "chart-column", "briefcase", "target", "percent", "users", "waypoints", "lock", "database-backup",
         "file-spreadsheet", "eye", "download", "book-open", "life-buoy", "shield-check", "globe", "wrench", "hammer")
MOVES = """<style>.flow{fill:none;stroke-width:3.4;stroke-linecap:round;stroke-dasharray:.1 13;animation:f 1.1s linear 5}
@keyframes f{to{stroke-dashoffset:-13.1}}@media(prefers-reduced-motion:reduce){.flow{animation:none}}</style>"""


def icon(name):
    return ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
            f"{ICONS[name]}</svg>")


def page(name, theme):
    body = (HERE / f"{name}.html").read_text(encoding="utf-8")
    height = int(re.match(r"<!-- (\d+) high -->", body)[1])
    body = re.sub(r"\{([a-z0-9-]+)\}", lambda m: icon(m[1]), body)
    style = (HERE / "pictures.css").read_text(encoding="utf-8")
    return (f'<!doctype html><html lang="en" class="{theme}"><meta charset="utf-8"><title>{name}</title>'
            f"<style>@page{{size:{WIDTH}px {height}px;margin:0}}body{{height:{height}px}}{style}</style><body>{body}</body></html>"), height


def draw(browser, name, theme, folder):
    html, height = page(name, theme)
    view = browser.new_page(viewport=dict(width=WIDTH, height=height))
    view.set_content(html)
    view.evaluate("document.fonts.ready")
    spill = view.evaluate("""() => [...document.querySelectorAll('body *')].filter(e => !e.closest('svg') &&
        (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline' || e.getBoundingClientRect().right > innerWidth + 1 ||
         e.getBoundingClientRect().bottom > innerHeight + 1)).map(e => e.className + ' ' + e.textContent.trim().slice(0, 40))""")
    if spill:
        print(f"{name}: these don't fit: {spill}", file=sys.stderr)
    flows = view.evaluate("""() => [...document.querySelectorAll('[data-flow]')].map(p => [p.getAttribute('d'), getComputedStyle(p).stroke])""")
    pdf, raw, small = (folder / f"{name}-{theme}.{end}" for end in ("pdf", "raw.svg", "svg"))
    view.pdf(path=pdf, width=f"{WIDTH}px", height=f"{height}px", print_background=True, prefer_css_page_size=True)
    view.close()
    subprocess.run(["pdftocairo", "-svg", pdf, raw], check=True)
    subprocess.run(["svgo", "--config", HERE / "svgo.config.js", "-q", "-i", raw, "-o", small], check=True)
    svg = small.read_text(encoding="utf-8")
    svg = re.sub(r'<svg [^>]*>', f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{WIDTH}" height="{height}" '
                 f'viewBox="0 0 {WIDTH * .75:g} {height * .75:g}">', svg, count=1)
    if "xlink:" not in svg.split(">", 1)[1]:
        svg = svg.replace(' xmlns:xlink="http://www.w3.org/1999/xlink"', "", 1)
    if flows:  # PDF units are three quarters of a pixel.
        moving = "".join(f'<path class="flow" d="{d}" stroke="{color}"/>' for d, color in flows)
        svg = svg.removesuffix("</svg>") + f'{MOVES}<g transform="scale(.75)">{moving}</g></svg>'
    (OUT / f"{name}-{theme}.svg").write_text(svg + "\n", encoding="utf-8")
    return len(svg)


def tiles():
    folder = OUT / "icons"
    folder.mkdir(exist_ok=True)
    for name in TILES:
        folder.joinpath(f"{name}.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="44" height="44" viewBox="0 0 44 44"><rect width="44" height="44" rx="11" fill="#dcf3e8"/>'
            '<g transform="translate(10 10)" fill="none" stroke="#087455" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
            f"{ICONS[name]}</g></svg>\n", encoding="utf-8")


def main(names):
    for tool in ("pdftocairo", "svgo"):
        if not shutil.which(tool):
            sys.exit(f"{tool} is missing. The top of this file says how to get it.")
    from playwright.sync_api import sync_playwright
    OUT.mkdir(parents=True, exist_ok=True)
    tiles()
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as play, play.chromium.launch(channel="chrome") as browser:
        for name in names or sorted(p.stem for p in HERE.glob("*.html")):
            print(name, *(f"{draw(browser, name, theme, Path(folder)) // 1024} KB" for theme in ("light", "dark")))


if __name__ == "__main__":
    main(sys.argv[1:])
