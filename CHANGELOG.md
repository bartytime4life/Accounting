# What has changed

The newest changes are first. Books upgrade themselves when a newer Ledger opens them. [Update Ledger](docs/install.md#keep-it-up-to-date) to get these.

## December 2026

### Operations

- With the other apps connected, Ledger now tells Operations whether unpaid bills add up to accounts payable, what the inventory account holds and which shipments still need an invoice. Operations can then run three checks that had nothing to go on. [What is in the summary](docs/suite.md#what-is-shared-and-what-isnt).

### Payroll

- **Journal → New entry → Fill in from Payroll** reads the file that the suite's new Payroll app makes for each payday. You check the entry and post it, and the same payroll can't be posted twice. [How it works](docs/help/journal.md#post-a-payday-from-payroll).

### Unfinished forms and an assistant

- An invoice, bill, estimate or journal entry you haven't saved comes back after the browser closes or Ledger restarts, now without the other business apps too ([#71](https://github.com/bartytime4life/Accounting/pull/71)). [How it works](docs/help/home.md#if-youre-interrupted).
- **Ask Qwen** is an optional assistant that explains bookkeeping. It runs on your own computer, and can't see or change your books ([#73](https://github.com/bartytime4life/Accounting/pull/73)). [Add it](docs/install.md#add-the-assistant).
- On a phone, you can scroll the last amount on a page clear of the **Ask Qwen** button.
- A server keeps unfinished forms with the books. A Linux server no longer shows a warning in every form.
- Try one [sample payment](docs/payment.html) without installing anything ([#69](https://github.com/bartytime4life/Accounting/pull/69)), or download a [demo kit](https://github.com/bartytime4life/Business-Central-storage-Backup/releases/latest/download/BusinessSuiteDemoKit.zip) with an example from every app in the suite ([#74](https://github.com/bartytime4life/Accounting/pull/74)).
- The guides cover the three apps that joined the suite: Maintenance, Compliance & Safety, and Continuing Education & Training. They also use the suite's new **Connect the apps**, which [asks three questions](docs/suite.md#connect-them-on-one-windows-computer) instead of needing commands.

### Backups and updates

- Every backup checks the attached files, and a restore puts back one that was lost or damaged ([#59](https://github.com/bartytime4life/Accounting/pull/59), [#65](https://github.com/bartytime4life/Accounting/pull/65)).
- A missing or damaged attached file no longer stops backups. Ledger backs up the books and every other file, and **Settings → Backups** names that one and its invoice or bill until it is attached again. The same page says when automatic backups have stopped.
- One damaged file no longer stops the recovery of a whole server. Ledger brings back everything else, says plainly that the recovery isn't complete, and [lists what is missing](docs/troubleshooting.md#after-an-incomplete-recovery).
- Ledger comes back by itself after an update when its folder has a space in its name ([#60](https://github.com/bartytime4life/Accounting/pull/60)).
- Setting up a Windows server from a downloaded ZIP no longer stops at the shared desktop backup ([#58](https://github.com/bartytime4life/Accounting/pull/58)).
- In the income statement PDF, shares of revenue stay right when an account is named like the total ([#66](https://github.com/bartytime4life/Accounting/pull/66)).

### Charts and lists

- **Home** shows income, expenses and profit for each month, and your cash from day to day ([#62](https://github.com/bartytime4life/Accounting/pull/62)).
- The income statement, balance sheet and cash flow open with a chart, and compare with a year earlier.
- Bars show how late each customer is, what each job earned and how much of a budget is left.
- PDFs of the reports carry your business's name.
- On phones and tablets, wide lists become cards, so no amount is cut off ([#64](https://github.com/bartytime4life/Accounting/pull/64)).
- On an iPad or iPhone, date fields no longer run into each other.
- On a phone, the pages are behind one **Menu** button, so your figures come first.
- An open invoice or bill reads like one on paper, and every date reads like Dec 17, 2026.
- Browser tabs and bookmarks show Ledger's green mark.

### Guides, help and a demo

- **Help** is built into both editions. It opens at the topic for the page you're on, and works offline.
- `Demo.cmd` opens Ledger on two years of made-up books, with orders and shipments from the other apps.
- The [tour](docs/tour.md) starts with one sale you can watch from start to finish, and there is a [two-page overview](docs/ledger-overview.pdf) to print or send.
- New guides cover installing, uninstalling, the Business Suite, how Ledger works, security, backups, troubleshooting and what has been tested.
- **Bills** opens again for a company with an unpaid bill for a Purchasing Manager order ([#61](https://github.com/bartytime4life/Accounting/pull/61)).

### Invoices and bills

- See who owes what, by how late it is, and send each customer a statement ([#13](https://github.com/bartytime4life/Accounting/pull/13)). See the same as of any past date ([#54](https://github.com/bartytime4life/Accounting/pull/54)).
- Download invoices as PDFs with your own business details ([#9](https://github.com/bartytime4life/Accounting/pull/9)), or have Ledger email them ([#39](https://github.com/bartytime4life/Accounting/pull/39)), along with estimates and statements ([#42](https://github.com/bartytime4life/Accounting/pull/42)).
- Quote a price with an estimate, then turn it into an invoice ([#23](https://github.com/bartytime4life/Accounting/pull/23)).
- Repeat invoices ([#19](https://github.com/bartytime4life/Accounting/pull/19)) and bills ([#34](https://github.com/bartytime4life/Accounting/pull/34)). A person still posts each one.
- Pay several invoices or bills with one payment ([#17](https://github.com/bartytime4life/Accounting/pull/17)).
- Give credits and refunds ([#21](https://github.com/bartytime4life/Accounting/pull/21)), and undo a wrong payment or entry ([#32](https://github.com/bartytime4life/Accounting/pull/32)).
- Attach receipts to bills and invoices ([#24](https://github.com/bartytime4life/Accounting/pull/24)).
- Bill part quantities, and reuse past descriptions and prices ([#33](https://github.com/bartytime4life/Accounting/pull/33)).

### Bank and card statements

- Import the file your bank gives you, as it is: CSV, QFX, QBO or OFX ([#26](https://github.com/bartytime4life/Accounting/pull/26)).
- Sort many transactions at once, with suggestions from last time ([#25](https://github.com/bartytime4life/Accounting/pull/25)).
- Match one bank line to several entries ([#18](https://github.com/bartytime4life/Accounting/pull/18)).
- Reconcile credit cards, and pay bills by card ([#28](https://github.com/bartytime4life/Accounting/pull/28)).

### Reports and planning

- Start on a **Home** page with cash, balances and what needs doing ([#29](https://github.com/bartytime4life/Accounting/pull/29)).
- See the income statement month by month ([#31](https://github.com/bartytime4life/Accounting/pull/31)) or by job ([#35](https://github.com/bartytime4life/Accounting/pull/35)).
- Set budgets, and share the ones you choose with the other apps ([#51](https://github.com/bartytime4life/Accounting/pull/51)).
- Add up what each contractor was paid, for Form 1099-NEC ([#30](https://github.com/bartytime4life/Accounting/pull/30)).
- Close a finished month or year ([#14](https://github.com/bartytime4life/Accounting/pull/14)).
- Export everything as spreadsheets ([#22](https://github.com/bartytime4life/Accounting/pull/22)).

### The online edition

- Sign-in, several companies, a role for each person, a permanent change history, and daily backups that are checked ([#1](https://github.com/bartytime4life/Accounting/pull/1)). Two-step sign-in ([#5](https://github.com/bartytime4life/Accounting/pull/5)).
- Setting up a company picks starter accounts for the type of business, and brings in opening balances ([#2](https://github.com/bartytime4life/Accounting/pull/2)).
- Customers, vendors, sales tax, and voiding ([#3](https://github.com/bartytime4life/Accounting/pull/3)).
- Move in from other accounting software, by file or by connecting once ([#6](https://github.com/bartytime4life/Accounting/pull/6)).
- Guides and setup for a Linux server ([#4](https://github.com/bartytime4life/Accounting/pull/4)) and a Windows server without Docker ([#10](https://github.com/bartytime4life/Accounting/pull/10)).

### The Business Suite

- Enter bills from Purchasing Manager's orders ([#27](https://github.com/bartytime4life/Accounting/pull/27)), and hold a payment until the goods arrive ([#36](https://github.com/bartytime4life/Accounting/pull/36)). Purchasing Manager sees which orders are billed and paid ([#40](https://github.com/bartytime4life/Accounting/pull/40)).
- Invoice what Shipping & Receiving sent ([#41](https://github.com/bartytime4life/Accounting/pull/41)), and credit what came back ([#45](https://github.com/bartytime4life/Accounting/pull/45)).
- Connect the apps on a Windows server with one command ([#49](https://github.com/bartytime4life/Accounting/pull/49)). On a PC, `Launch.cmd` opens the connected edition ([#57](https://github.com/bartytime4life/Accounting/pull/57)).
- Install from a downloaded ZIP, with Python and Node.js added when they're missing ([#52](https://github.com/bartytime4life/Accounting/pull/52)).
- A daily backup of every app, automatic updates, and drafts of unfinished forms, on Windows.
