"""Build the GitHub wiki from the guides in docs, so the words live in one place.

    python tools/build_wiki.py FOLDER

GitHub runs this after each change to the guides on main and publishes the result (.github/workflows/wiki.yml). A wiki has no
folders, so every guide becomes one page, links point at the wiki's own pages, and pictures come from the repository.
"""
import posixpath
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "bartytime4life/Accounting"
WIKI, FILES = f"https://github.com/{REPO}/wiki", f"https://github.com/{REPO}/blob/main/"
PICTURES = f"https://raw.githubusercontent.com/{REPO}/main/"
# The groups in the sidebar, and the page each guide becomes. A page's name is also its title.
PAGES = (
    ("Start here", (("docs/tour.md", "Tour of Ledger"), ("docs/install.md", "Install Ledger"), ("docs/help/getting-started.md", "Getting started"),
                    ("docs/help/home.md", "Finding your way around"), ("docs/help/moving-in.md", "Moving in from other software"),
                    ("docs/faq.md", "Questions and answers"))),
    ("Money in and out", (("docs/help/invoices.md", "Invoices"), ("docs/help/estimates.md", "Estimates"), ("docs/help/bills.md", "Bills"),
                          ("docs/help/bank.md", "Bank and credit card statements"))),
    ("See how you're doing", (("docs/help/reports.md", "Reports"), ("docs/help/budgets.md", "Budgets"), ("docs/help/jobs.md", "Jobs"),
                              ("docs/help/sales-tax.md", "Sales tax"))),
    ("Keep it tidy", (("docs/help/contacts.md", "Customers, vendors and 1099 totals"), ("docs/help/journal.md", "Accounts and journal entries"),
                      ("docs/help/fixing-mistakes.md", "Fixing mistakes"), ("docs/help/closing.md", "Closing the books"),
                      ("docs/help/people.md", "People and signing in"), ("docs/help/backups.md", "Using backups"))),
    ("The other apps", (("docs/suite.md", "The Business Suite"), ("docs/help/orders-and-shipments.md", "Orders and shipments"))),
    ("Look something up", (("docs/help/README.md", "Help topics"), ("docs/help/ask-qwen.md", "Ask Qwen"), ("docs/help/words.md", "Bookkeeping words"),
                           ("docs/help/messages.md", "Messages and what to do"), ("docs/troubleshooting.md", "Troubleshooting"), ("docs/reference.md", "Reference"))),
    ("Trust it", (("docs/how-it-works.md", "How Ledger works"), ("docs/security.md", "Security"), ("docs/backups.md", "Backups"), ("docs/status.md", "Status"))),
    ("Run it", (("docs/server-windows.md", "Windows server"), ("docs/server.md", "Linux server"), ("docs/email.md", "Email"), ("docs/connections.md", "Connections"),
                ("docs/uninstall.md", "Uninstall Ledger"), ("docs/development.md", "Change the program"))))
NOTES = dict(NOTE="Note", TIP="Tip", IMPORTANT="Important", WARNING="Warning", CAUTION="Caution")


def address(title):
    """Where GitHub puts a page."""
    return f"{WIKI}/{title.replace(' ', '-').replace(',', '')}"


TITLES = {"docs/README.md": "Home", **{file: title for _, pages in PAGES for file, title in pages}}


def moved(link, file):
    """The same link from a wiki page."""
    if re.match(r"[a-z]+:|#", link):
        return link
    path, _, part = link.partition("#")
    path = posixpath.normpath(posixpath.join(posixpath.dirname(file), path))
    if path in TITLES:
        return (WIKI if TITLES[path] == "Home" else address(TITLES[path])) + (f"#{part}" if part else "")
    if re.search(r"\.(svg|webp|jpg|png)$", path):
        return PICTURES + path
    return FILES + path + (f"#{part}" if part else "")


def page(file):
    """One guide as a wiki page. GitHub shows the title itself, so the heading goes."""
    text = (ROOT / file).read_text(encoding="utf-8").partition("\n")[2].lstrip()
    # A wiki doesn't switch pictures between light and dark, and shows notes as plain quotes.
    text = re.sub(r'<p><picture>\s*<source[^>]*>\s*<img alt="([^"]*)" src="([^"]*)">\s*</picture></p>', r"![\1](\2)", text)
    text = re.sub(r"^> \[!(\w+)\]$", lambda m: f"> **{NOTES[m[1]]}**\n>", text, flags=re.M)
    parts = re.split(r"(^```.*?^```$|`[^`\n]+`)", text, flags=re.M | re.S)  # Code stays as it is.
    return "".join(part if n % 2 else re.sub(r'(\]\(|(?:src|href)=")([^)"\s]+)', lambda m: m[1] + moved(m[2], file), part) for n, part in enumerate(parts))


def shown(file):
    """A picture from the front page of the repository, with its words."""
    tag = next(tag for tag in re.findall(r"<img [^>]*>", (ROOT / "README.md").read_text(encoding="utf-8")) if f'src="{file}"' in tag)
    words = re.search(r'alt="([^"]*)"', tag)[1]
    return f"![{words}]({PICTURES}{file})"


def build():
    """Every page of the wiki: {file name: text}."""
    made = {f"{title.replace(' ', '-').replace(',', '')}.md": page(file) for file, title in TITLES.items()}
    topics = "\n".join(f"- **{group}:** " + " · ".join(f"[{title}]({address(title)})" for _, title in pages) for group, pages in PAGES)
    made["Home.md"] = (
        f"{shown('docs/images/banner.webp')}\n\n"
        f"Ledger keeps the books of a small business on its own computer or server. **[Take the tour]({address('Tour of Ledger')})**, "
        f"**[try the demo]({address('Install Ledger')}#try-the-demo)** or **[install it]({address('Install Ledger')})**.\n\n"
        f"{shown('docs/images/facts-light.svg')}\n\n{shown('docs/images/app/sale.webp')}\n\n{made['Home.md'].rstrip()}\n\n## Every page\n\n{topics}\n")
    made["_Sidebar.md"] = f"**[Ledger]({WIKI})**\n" + "".join(
        f"\n**{group}**\n\n" + "".join(f"- [{title}]({address(title)})\n" for _, title in pages) for group, pages in PAGES)
    made["_Footer.md"] = (f"Made from [the guides in the repository]({FILES}docs/README.md), so change them there. "
                          f"[What has been tested]({address('Status')}) · [Report a security problem]({FILES}SECURITY.md)\n")
    return made


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Name the folder to put the wiki in.")
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in build().items():
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {len(build())} pages to {folder}")
