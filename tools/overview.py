"""Make docs/ledger-overview.pdf, two pages about Ledger to print or to send to someone who might want it.

    python tools/overview.py
    python tools/overview.py ../mine.pdf "Pat Lee" "555-0100 · pat@example.com"

The second way makes a copy that says who to ask. Keep that copy out of the repository, which is public.
The pictures are the ones in docs/images/app, so run shoot.py first if a page has changed. This needs Google Chrome and two packages:

    python -m pip install playwright==1.62.0 pillow
"""
import base64
import io
import re
import sys
from html import escape
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

from pictures import draw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src import twostep

SITE = "https://github.com/bartytime4life/Accounting"
MARK = '<svg viewBox="0 0 28 28"><rect width="28" height="28" rx="6.5" fill="#9de3c3"/><path d="M8 7v14h13M13 7v9h8" fill="none" stroke="#133431" stroke-width="2.5"/></svg>'
EDGE = 33  # The clear space for the shadow around a picture from shoot.py.


def web(kind, data):
    """A file as an address, so that the page needs nothing else."""
    return f"data:{kind};base64,{base64.b64encode(data).decode()}"


def fonts():
    """Inter from the folder of pictures, so that the words look the same whatever this computer has."""
    return "<style>" + "".join(
        f"@font-face{{font-family:Inter;font-weight:{weight};src:url({web('font/woff2', (draw.HERE / 'fonts' / f'inter-{weight}.woff2').read_bytes())})}}"
        for weight in (400, 500, 600, 700)) + "</style>"


def picture(name, width, box=None, behind="#fff"):
    """A picture from shoot.py without its shadow, as a JPEG, which a PDF keeps small."""
    with Image.open(draw.OUT / "app" / f"{name}.webp") as image:
        image = image.convert("RGBA").crop(box or (EDGE, EDGE, image.width - EDGE, image.height - EDGE))
    flat = Image.new("RGB", image.size, behind)
    flat.paste(image, mask=image.getchannel("A"))
    data = io.BytesIO()
    flat.resize((width, round(width * flat.height / flat.width)), Image.LANCZOS).save(data, "JPEG", quality=88, optimize=True)
    return web("image/jpeg", data.getvalue())


def code(text):
    """A QR code for a phone's camera."""
    rows = twostep.squares(text)
    path = "".join(f"M{x} {y}h1v1h-1z" for y, row in enumerate(rows) for x, dot in enumerate(row) if int(dot))
    return f'<svg viewBox="0 0 {len(rows)} {len(rows)}"><path d="{path}" fill="#0b2b2e"/></svg>'


def main(file=None, name=None, reach=None):
    file = Path(file).resolve() if file else ROOT / "docs" / "ledger-overview.pdf"
    if name and ROOT in file.parents:
        sys.exit("Save a copy with your own details outside this folder. The repository is public.")
    contact = "<h3>Look around first</h3><p>The demo opens Ledger on two years of made-up books, and deletes them when you stop it. "
    contact += f'Get it, take the tour and read the guides at <a href="{SITE}">{SITE.removeprefix("https://")}</a></p>'
    if name:
        contact = f'<h3>{escape(name)}</h3><p>{escape(reach or "")}<br>Demo, tour and guides: <a href="{SITE}">{SITE.removeprefix("https://")}</a></p>'
    parts = dict(mark=MARK, desk=picture("home", 1920), phone=picture("phones", 600, (EDGE, EDGE, 675 - EDGE, 1356 - EDGE)), income=picture("income", 1100),
                 papers=picture("papers", 1100, (0, 9, 1846, 1249), "#e4f0ea"), qr=code(SITE), contact=contact)
    html = (Path(__file__).parent / "overview.html").read_text(encoding="utf-8")
    html = re.sub(r"\{([a-z0-9-]+)\}", lambda m: parts.get(m[1]) or draw.icon(m[1]), html)
    with sync_playwright() as play, play.chromium.launch(channel="chrome") as browser:
        page = browser.new_page(viewport=dict(width=816, height=1056))
        page.set_content(f'<!doctype html><html lang="en"><meta charset="utf-8">{fonts()}{html}</html>')
        page.evaluate("Promise.all([document.fonts.ready, ...[...document.images].map(i => i.decode())])")
        page.pdf(path=file, prefer_css_page_size=True, print_background=True, tagged=True)
    print(f"{file}: {file.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main(*sys.argv[1:4])
