# Change the program

Ledger is Python and plain JavaScript. There is nothing to compile, so a change shows when you restart it and reload the page.

- [Set it up](#set-it-up)
- [Where things are](#where-things-are)
- [Rules worth knowing](#rules-worth-knowing)
- [Run the tests](#run-the-tests)
- [Change the help, pictures or wiki](#change-the-help-pictures-or-wiki)
- [Propose a change](#propose-a-change)

## Set it up

You need [Git](https://git-scm.com/downloads) and [Python](https://www.python.org/downloads/) 3.11 or later. On Windows, in PowerShell:

```powershell
git clone https://github.com/bartytime4life/Accounting.git ledger
cd ledger
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools\demo.py
```

On a Mac or Linux, use `python3` for the first command and `.venv/bin/python` after that.

`tools/demo.py` opens the online edition with made-up books and never touches `data`, so it's the safest place to try a change. To run Ledger itself, start `src/app.py` for the single-user app or `src/online.py --open` for the online edition.

## Where things are

| Folder or file | What it holds |
| --- | --- |
| `src/app.py` | The single-user server, the books database and the reports' data |
| `src/online.py`, `src/tenancy.py` | The online edition: sign-in, companies, roles, history and backups |
| `src/billing.py`, `src/bank.py`, `src/tax.py` and others | One part of the bookkeeping each. Every rule about money is checked here |
| `src/index.html`, `src/app.js` and the other scripts | The pages. A script usually has the same name as the Python file behind it |
| `src/local_qwen.py`, `src/qwen.js`, `src/qwen.css` | The [assistant](help/ask-qwen.md). Its notes are in `QWEN.md` |
| `src/help.html` | The help inside Ledger. It is made from `docs/help`, so don't edit it by hand |
| `docs` | The guides. `docs/help` is the help, `docs/images` the pictures |
| `docs/alignment` | Rules shared by all the business apps |
| `deploy` | The server setups for Linux and Windows |
| `tools` | The demo, and what makes the help page, pictures and wiki |
| `tests` | The tests |
| `*.cmd`, `*.ps1` | Setup and launchers for Windows |

## Rules worth knowing

**Money**

- Amounts are whole cents, in Python as integers and in JavaScript as `BigInt`. Only the position of something in a chart may be an ordinary number.
- The server checks everything again, whatever the page sent. A page may help, but it isn't the guard.
- Each posting has a `request_id`, so sending it twice posts it once.
- Posted entries are never edited or deleted. A correction is a new entry.

**Books that already exist**

- Each part adds the tables and columns it needs when books are opened, so older books and backups upgrade themselves.
- A change has to open books made by every earlier version. Add to them, and don't rename or remove what is there.

**The pages**

- Nothing loads from another website. The content security policy blocks it, along with scripts and styles written inside a page.
- Text from the books goes through `esc()` before it becomes HTML.
- Everything has to work with a keyboard and on a screen 320 pixels wide.

**The other apps**

- `docs/alignment` and its checksums are the same in all the apps. Change them everywhere at once, or not at all.
- `CentralStorage.zip`, `src/disk-drafts.js`, `src/restart-client.js`, `src/suite_drafts.py` and `src/suite_restart.py` are copies from [Central Storage Backup](https://github.com/bartytime4life/Business-Central-storage-Backup). Change them there.

**Private information**

- The repository is public. No real names, books, bank files, addresses or keys, not even in a test or a screenshot. Use `example.com` addresses and made-up companies. `tests/test_private.py` checks.

## Run the tests

| What | Command | You also need |
| --- | --- | --- |
| Bookkeeping, sign-in, backups and the guides | `python -m unittest discover -s tests` | |
| The scripts in the pages | `node --test tests/*.test.js` | Node.js 20 or later |
| Orders, shipments and invoices in a real browser, at six screen sizes | `python -m tests.browser_shipping` | Google Chrome, and `python -m pip install playwright==1.62.0` |

Use the Python in `.venv`. The browser test saves pictures of what it saw in `reports`.

On Windows, every start of Ledger also asks for the shared backup. Set `CENTRAL_BACKUP_ON_START=0` while testing.

GitHub runs all of these on each pull request, on Python 3.11 and 3.13. It also installs Ledger from the ZIP and as a server on a real Windows computer. Merge a change only when all seven checks have passed.

## Change the help, pictures or wiki

The guides in `docs` are the one place where words live. The help inside Ledger and the wiki are made from them.

| After changing | Run | It updates |
| --- | --- | --- |
| Anything in `docs/help` | `python tools/build_help.py` | `src/help.html` |
| A drawing in `tools/pictures` | `python tools/pictures/draw.py NAME` | `docs/images/NAME-light.svg` and `-dark.svg` |
| How a page of Ledger looks | `python tools/shoot.py NAME` | `docs/images/app/NAME.webp`. `banner` makes the banner and the picture for shared links |
| The Invoices, Reconcile or Home page | `python tools/film.py` | The moving tour, `docs/images/app/sale.webp` |
| `tools/overview.html`, or the pictures in it | `python tools/overview.py` | `docs/ledger-overview.pdf`. The top of the script shows how to make a copy with your own name and phone number |
| Any guide | Nothing | The wiki, by itself, once the change is on `main` |

The top of each script says what it needs. The tests fail when the help page is out of date, a link or picture is missing, or a guide names a button that Ledger doesn't have.

**The assistant in pictures.** The **Ask Qwen** button is on every page, but the pictures leave it out, so they stay the same when it changes. Only `ask.webp` shows it. No picture shows an answer, because each answer is different.

**The wiki.** GitHub starts a wiki only from its website. The first time, turn on **Wikis** under **Settings → General → Features**, open the **Wiki** tab, choose **Create the first page** and save it as it is. Then open **Actions → Wiki → Run workflow**. From then on, every change to a guide on `main` replaces the wiki, so edit the guides and not the wiki.

**Writing.** Short sentences, everyday words, and the name on the button in bold. Say what isn't tested. A reader who trusts the small things trusts the books.

## Propose a change

1. Make a branch, change one thing, and add a test that fails without it.
2. Run the tests above.
3. Open a pull request that says what changed for the person using Ledger, and how you checked it.

Anything merged to `main` reaches computers with the suite installer within minutes. Treat a merge as a release.
