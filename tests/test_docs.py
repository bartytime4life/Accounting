"""The guides agree with each other and with Ledger: links, pictures, names of buttons, the help page, the wiki and the demo."""
import html
import os
import re
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from src import app, tenancy
from tools import build_help, build_wiki

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
GUIDES = sorted([*ROOT.glob("*.md"), *DOCS.glob("*.md"), *(DOCS / "help").glob("*.md")])
HERE = f"https://github.com/{build_wiki.REPO}/blob/main/"
# Names that the pages put together from parts, so they can't be found whole.
BUILT = {f"{verb} {kind}" for verb in ("New", "Post") for kind in ("invoice", "bill")} | {"New customer", "New vendor", "Show more", "Starts …"}


def prose(text):
    """The text without its code, where a bracket or a star is only that."""
    return re.sub(r"^```.*?^```$|`[^`\n]+`", "", text, flags=re.M | re.S)


def links(text):
    """Every address in a guide: Markdown links and pictures, and the ones in HTML."""
    text = prose(text)
    return re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'(?:src|srcset|href)="([^"]+)"', text)


def anchors(text):
    """The places in a guide that a link can go to."""
    found, seen = set(re.findall(r'<a id="([^"]+)"', text)), {}
    for title in re.findall(r"^#+ (.+)$", re.sub(r"^```.*?^```$", "", text, flags=re.M | re.S), flags=re.M):
        name = build_help.slug(title)
        seen[name] = seen.get(name, 0) + 1
        found.add(name if seen[name] == 1 else f"{name}-{seen[name] - 1}")
    return found


class GuidesTest(unittest.TestCase):
    def test_links_go_somewhere(self):
        for guide in GUIDES:
            for link in links(guide.read_text("utf-8")):
                if link.startswith(HERE):
                    file, _, part = link.removeprefix(HERE).partition("#")
                    path = ROOT / file
                elif re.match(r"[a-z]+:", link):
                    continue
                else:
                    file, _, part = link.partition("#")
                    path = (guide.parent / file).resolve() if file else guide
                with self.subTest(guide=guide.name, link=link):
                    self.assertTrue(path.exists(), "Nothing is there.")
                    if part:
                        self.assertIn(part, anchors(path.read_text("utf-8")))

    def test_pictures(self):
        used = set()
        for guide in GUIDES:
            text = guide.read_text("utf-8")
            with self.subTest(guide=guide.name):
                self.assertFalse(re.findall(r"!\[\s*\]", text), "Say what the picture shows.")
                self.assertFalse([i for i in re.findall(r"<img [^>]*>", text) if ' alt="' not in i])
            used |= {(guide.parent / link).resolve() for link in links(text) if re.search(r"\.(svg|webp)$", link)}
        found = {p for p in (DOCS / "images").rglob("*") if p.is_file()}
        # GitHub's settings use this one, for links to the repository.
        self.assertEqual({p.name for p in found - used}, {"social.jpg"}, "A picture that no guide shows.")
        for path in found:
            with self.subTest(picture=path.name):
                self.assertLess(path.stat().st_size, 1_500_000 if path.name == "sale.webp" else 250_000, "Pictures go to every computer, so keep them small.")
                if path.suffix == ".svg":
                    self.assertNotRegex(path.read_text("utf-8"), r"<script|<foreignObject|\bon\w+=|href=\"(?!#|data:image/)")

    def test_names_of_buttons(self):
        """Bold in the help is a name on the screen. A renamed button has to be renamed here too."""
        pages = html.unescape("".join(p.read_text("utf-8") for p in (ROOT / "src").iterdir()
                                      if p.suffix in (".py", ".js", ".html") and not p.name.startswith("help.")))
        for guide in (DOCS / "help").glob("*.md"):
            for bold in re.findall(r"\*\*(.+?)\*\*", prose(guide.read_text("utf-8"))):
                for name in bold.split(" → "):
                    with self.subTest(guide=guide.name, name=name):
                        self.assertTrue(name in BUILT or name in pages, "Ledger has nothing with this name.")

    def test_help_page_is_current(self):
        self.assertEqual((ROOT / "src" / "help.html").read_text("utf-8"), build_help.build(), "Run python tools/build_help.py.")

    def test_every_page_has_help(self):
        page = (ROOT / "src" / "help.html").read_text("utf-8")
        ids = set(re.findall(r'id="([^"]+)"', page))
        names = re.findall(r'data-page="\d+">([^<]+)</button>', (ROOT / "src" / "index.html").read_text("utf-8"))
        self.assertGreater(len(names), 10)
        self.assertLessEqual({n.lower().replace(" ", "-") for n in names}, ids)
        self.assertLessEqual(set(re.findall(r'href="#([^"]+)"', page)), ids)

    def test_wiki(self):
        made = build_wiki.build()
        self.assertEqual(set(build_wiki.TITLES), {p.relative_to(ROOT).as_posix() for p in GUIDES if p.parent != ROOT}, "Give every guide a page in the wiki.")
        self.assertEqual(len(made), len(build_wiki.TITLES) + 2)
        for name, text in made.items():
            self.assertNotRegex(prose(text), r"<picture|\[!")
            for link in links(text):
                with self.subTest(page=name, link=link):
                    if link.startswith(build_wiki.PICTURES):
                        self.assertTrue((ROOT / link.removeprefix(build_wiki.PICTURES)).is_file())
                    elif link.startswith(HERE):
                        self.assertTrue((ROOT / link.removeprefix(HERE).partition("#")[0]).exists())
                    elif link.startswith(build_wiki.WIKI):
                        page, _, part = link.removeprefix(build_wiki.WIKI).lstrip("/").partition("#")
                        self.assertIn(f"{page or 'Home'}.md", made)
                        if part:
                            self.assertIn(part, anchors(made[f"{page or 'Home'}.md"]))
                    else:
                        self.assertRegex(link, "^#|https?://")
                        if link.startswith("#"):
                            self.assertIn(link[1:], anchors(text))


class DemoTest(unittest.TestCase):
    def test_leftovers(self):
        """A closed window leaves its folder. The next demo deletes that one, but not one that is starting or on another port."""
        from tools import demo
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(tempfile, "tempdir", folder):
            for name in ("ledger-demo-8770-old", "ledger-demo-8770-new", "ledger-demo-8771-old"):
                (Path(folder) / name / "ledger").mkdir(parents=True)
                if name.endswith("old"):
                    os.utime(Path(folder) / name, (0, 0))
            demo.clear(8770)
            self.assertEqual({p.name for p in Path(folder).iterdir()}, {"ledger-demo-8770-new", "ledger-demo-8771-old"})

    def test_books_and_help(self):
        """The demo fills its books through Ledger's own checks, so this fails when a change breaks one of them."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, mock.patch.dict(tenancy.SCRYPT, n=2):
            from tools import demo
            made = demo.Demo(Path(folder), 8770)
            with closing(made.store.books(made.company, dict(id=made.owner, name="", email=""), "/books")) as db:
                books = app.snapshot(db)
            self.assertFalse(sum(int(line["cents"]) for entry in books["entries"] for line in entry["lines"]))
            for part in ("contacts", "documents", "estimates", "repeats", "jobs", "budgets"):
                self.assertTrue(books[part], part)
            self.assertTrue(any(account["waiting"] for account in books["bank"]))
            # Help opens without signing in.
            for path, kind in (("/help", "text/html"), ("/help.css", "text/css"), ("/help.js", "text/javascript"), ("/icon.svg", "image/svg+xml")):
                seen = {}
                page = b"".join(made.site(dict(REQUEST_METHOD="GET", PATH_INFO=path, HTTP_HOST=made.site.host, REMOTE_ADDR="127.0.0.1"),
                                          lambda status, head: seen.update(dict(head), status=status)))
                self.assertEqual((seen["status"][:3], seen["Content-Type"].split(";")[0]), ("200", kind))
                self.assertEqual(page, (ROOT / "src" / Path(path[1:]).with_suffix(Path(path).suffix or ".html")).read_bytes())


if __name__ == "__main__":
    unittest.main()
