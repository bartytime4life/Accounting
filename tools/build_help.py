"""Build src/help.html, the help inside the app, from the guides in docs/help.

    python tools/build_help.py

Run it after changing anything in docs/help. A test fails when the two don't match. It understands only the Markdown those
guides use: headings, paragraphs, lists, tables, notes, links, bold and code.
"""
import json
import re
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUIDES, PAGE = ROOT / "docs" / "help", ROOT / "src" / "help.html"
ONLINE = "https://github.com/bartytime4life/Accounting/blob/main/docs/"
# The Help link opens the topic for the page you are on. These pages are part of a topic with another name.
PLACES = {"chart-of-accounts": "journal-chart-of-accounts", "trial-balance": "reports-trial-balance", "balance-sheet": "reports-balance-sheet",
          "income-statement": "reports-income-statement", "cash-flow": "reports-cash-flow", "reconcile": "bank"}
ICONS = {"getting-started": "flag", "home": "house", "moving-in": "truck", "invoices": "receipt-text", "estimates": "calculator", "bills": "receipt",
         "bank": "landmark", "reports": "chart-column", "budgets": "target", "jobs": "briefcase", "sales-tax": "percent", "contacts": "users", "journal": "book-open",
         "fixing-mistakes": "undo-2", "closing": "calendar-check", "people": "key-round", "backups": "database-backup", "orders-and-shipments": "package",
         "ask-qwen": "message-circle-question-mark", "words": "book-a", "messages": "life-buoy"}
NOTES = dict(NOTE="Note", TIP="Tip", IMPORTANT="Important", WARNING="Warning", CAUTION="Caution")


def slug(text):
    """The anchor GitHub gives a heading."""
    return re.sub(r"[^\w\- ]", "", re.sub(r"[*`]|\[([^\]]*)\]\([^)]*\)", r"\1", text).strip().lower()).replace(" ", "-")


def target(link, topic):
    """Where a link in a guide goes on the help page."""
    if re.match(r"https?:", link):
        return link
    file, _, part = link.partition("#")
    if file.startswith("../"):
        return ONLINE + link[3:]
    name = file.removesuffix(".md").replace("README", "help") or topic
    return f"#{name}-{part}" if part else f"#{name}"


def inline(text, topic):
    """Bold, code and links. Code is set aside first, because nothing inside it is Markdown."""
    kept = []

    def keep(match):
        kept.append(f"<code>{escape(match[1])}</code>")
        return f"\0{len(kept) - 1}\0"

    text = escape(re.sub(r"`([^`]+)`", keep, text))
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: f'<a href="{target(m[2], topic)}">{m[1]}</a>', text)
    return re.sub(r"\0(\d+)\0", lambda m: kept[int(m[1])], text)


def places(key):
    """Other names for this spot, so links to them land here."""
    return "".join(f'<a id="{name}"></a>' for name, where in PLACES.items() if where == key)


def cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def convert(text, topic):
    """The Markdown of one guide as HTML."""
    lines, out, at = text.splitlines(), [], 0
    item = re.compile(r"( *)([-*]|\d+\.) (.*)")

    def lists(indent):
        """A list and whatever is nested in it, from the current line."""
        nonlocal at
        tag, rows = "ol" if item.fullmatch(lines[at])[2][0].isdigit() else "ul", []
        while at < len(lines) and (found := item.fullmatch(lines[at])) and len(found[1]) >= indent:
            if len(found[1]) > indent:
                rows[-1] += lists(len(found[1]))
                continue
            at += 1
            rows.append(inline(found[3], topic))
        return f"<{tag}>" + "".join(f"<li>{row}</li>" for row in rows) + f"</{tag}>"

    while at < len(lines):
        line = lines[at]
        if not line.strip() or line.startswith("!["):  # Pictures are for reading elsewhere. Inside Ledger, the page itself is one click away.
            at += 1
        elif heading := re.fullmatch(r"(#+) (.*)", line):
            level, title = len(heading[1]), heading[2]
            key = topic if level == 1 else f"{topic}-{slug(title)}"
            out.append(f"<h1>{inline(title, topic)}</h1>" if level == 1 else f'<h{level} id="{key}">{places(key)}{inline(title, topic)}</h{level}>')
            at += 1
        elif line.startswith("|"):
            head = cells(line)
            at += 2
            rows = []
            while at < len(lines) and lines[at].startswith("|"):
                rows.append("<tr>" + "".join(f"<td>{inline(c, topic)}</td>" for c in cells(lines[at])) + "</tr>")
                at += 1
            out.append('<div class="scroll"><table><thead><tr>' + "".join(f"<th>{inline(c, topic)}</th>" for c in head) + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")
        elif line.startswith(">"):
            kind, body = "Note", []
            while at < len(lines) and lines[at].startswith(">"):
                words = lines[at][1:].strip()
                if note := re.fullmatch(r"\[!(\w+)\]", words):
                    kind = NOTES[note[1]]
                else:
                    body.append(words)
                at += 1
            out.append(f'<aside class="{kind.lower()}"><b>{kind}</b><p>{inline(" ".join(body), topic)}</p></aside>')
        elif item.fullmatch(line):
            out.append(lists(len(item.fullmatch(line)[1])))
        else:
            words = []
            while at < len(lines) and lines[at].strip() and not re.match(r"[#|>]|( *)([-*]|\d+\.) ", lines[at]):
                words.append(lines[at].strip())
                at += 1
            out.append(f"<p>{inline(' '.join(words), topic)}</p>")
    return "\n".join(out)


def topics():
    """The groups and guides on the help home page, in its order: (group, [(file, title, what it's for)])."""
    groups = []
    for line in (GUIDES / "README.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            groups.append((line[3:], []))
        elif found := re.fullmatch(r"- \[([^\]]+)\]\(([\w-]+)\.md\)(?:: (.*))?", line):
            groups[-1][1].append((found[2], found[1], found[3] or ""))
    return groups


def home(groups):
    """The first page: every guide as a card."""
    drawn = json.loads((ROOT / "tools" / "pictures" / "icons.json").read_text(encoding="utf-8"))
    out = ["<h1>How can we help?</h1>", "<p>Short guides to everything in Ledger. Search above, or choose a topic.</p>"]
    for group, found in groups:
        cards = "".join(f'<a class="card" href="#{name}"><svg viewBox="0 0 24 24" aria-hidden="true">{drawn[ICONS[name]]}</svg><b>{escape(title)}</b><span>{escape(about[:1].upper() + about[1:])}</span></a>'
                        for name, title, about in found)
        out.append(f'<h2>{escape(group)}</h2>\n<div class="cards">{cards}</div>')
    return "\n".join(out)


def build():
    groups, side, pages = topics(), [], []
    pages.append(f'<section class="topic" id="help">\n{home(groups)}\n</section>')
    for group, found in groups:
        side.append(f"<h2>{escape(group)}</h2><ul>" + "".join(f'<li><a href="#{name}">{escape(title)}</a></li>' for name, title, _ in found) + "</ul>")
        for name, _, _ in found:
            text = (GUIDES / f"{name}.md").read_text(encoding="utf-8")
            pages.append(f'<section class="topic" id="{name}">\n{places(name)}{convert(text, name)}\n</section>')
    side, body = "".join(side), "\n".join(pages)
    return f"""<!doctype html>
<html lang="en">
<!-- Made from docs/help by tools/build_help.py. Change the guides there, then run it. -->
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ledger help</title>
<link rel="icon" href="icon.svg">
<link rel="stylesheet" href="help.css">
<script defer src="help.js"></script>
<header><div class="bar">
<a class="brand" href="#help"><svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true"><rect width="28" height="28" rx="6" fill="#9de3c3"/><path d="M8 7v14h13M13 7v9h8" fill="none" stroke="#133431" stroke-width="2.5"/></svg>Ledger help</a>
<input type="search" id="find" placeholder="Search help" aria-label="Search help" autocomplete="off" hidden>
<a class="back" href="/">Open Ledger</a>
</div></header>
<div class="layout">
<nav aria-label="Help topics"><details open><summary>Topics</summary>{side}</details></nav>
<main>
<section id="results" aria-live="polite" hidden></section>
{body}
</main>
</div>
</html>
"""


if __name__ == "__main__":
    PAGE.write_text(build(), encoding="utf-8", newline="\n")
    print(f"Wrote {PAGE.relative_to(ROOT)}, {PAGE.stat().st_size // 1024} KB")
