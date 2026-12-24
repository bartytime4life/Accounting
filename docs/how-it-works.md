# How Ledger works

You record everyday work, such as an invoice, a bill or a bank file. Ledger turns each one into a balanced bookkeeping entry, and adds up every report from those entries. So the reports agree with each other, and with the work behind them.

<p><picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/how-dark.svg">
  <img alt="Work comes in as invoices, bills, payments and bank files. Ledger checks it and posts a balanced entry to the journal. The reports, budgets, job profit and exports are all added up from the journal" src="images/how-light.svg">
</picture></p>

- [One action, one balanced entry](#one-action-one-balanced-entry)
- [A month in Ledger](#a-month-in-ledger)
- [How the books stay right](#how-the-books-stay-right)
- [The two editions](#the-two-editions)
- [What runs, and where your data is](#what-runs-and-where-your-data-is)

## One action, one balanced entry

Bookkeeping has one rule. Every entry has two sides, called debits and credits, and they must be equal. You don't need to know which is which to use Ledger, because it works them out:

<p><picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/entry-dark.svg">
  <img alt="An invoice for 1,000 dollars of work plus 72.50 sales tax becomes one entry. Accounts receivable goes up by 1,072.50 as a debit. Service revenue of 1,000.00 and sales tax payable of 72.50 are the credits. Both sides total 1,072.50" src="images/entry-light.svg">
</picture></p>

| When you | Ledger debits | Ledger credits |
| --- | --- | --- |
| Post an invoice | Accounts receivable, for the total | The income account on each line, and Sales tax payable |
| Record a customer's payment | The bank account it went to | Accounts receivable |
| Post a bill | The expense or asset account on each line | Accounts payable |
| Pay a bill | Accounts payable | The bank account or credit card you used |
| Credit an invoice | The income accounts and Sales tax payable | Accounts receivable |
| Refund a customer | Accounts receivable | The bank account |
| Record a sales tax payment | Sales tax payable | The bank account |
| Sort a deposit from a bank file | The bank account | The account you choose |
| Sort a purchase from a bank file | The account you choose | The bank account or credit card |
| Void, undo or reverse something | Whatever was credited before | Whatever was debited before |

Anything else, such as payroll, goes in **Journal → New entry**, where you choose both sides. A file from the suite's Payroll fills them in for you. [Accounts and journal entries](help/journal.md) shows how.

## A month in Ledger

<p><picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/month-dark.svg">
  <img alt="As it happens: invoices, bills and payments. Each week: check Home for what is late or due. When statements arrive: import the bank file, sort and match. At month end: read the reports, then close the books" src="images/month-light.svg">
</picture></p>

| When | What you do | Where |
| --- | --- | --- |
| As it happens | Send invoices, enter bills, record payments and attach receipts | **Invoices**, **Bills** |
| Each week | See what is overdue, due soon or waiting | **Home** |
| When a statement arrives | Import the bank or card file, sort what's new and match the rest | **Reconcile** |
| At month end | Read the reports, share them with your accountant and close the month | **Balance sheet**, **Income statement**, **Cash flow**, **Journal** |
| Each quarter or year | Pay sales tax, check contractor totals for Form 1099-NEC and close the year | **Sales tax**, **Contacts** |

[Getting started](help/getting-started.md) walks through the first month.

## How the books stay right

Ledger's server makes these checks itself, whatever the page sends it:

- **Every entry balances.** An entry whose sides differ is refused. Amounts are kept in whole cents, so nothing is lost to rounding.
- **Nothing is posted twice.** Each form carries its own number. A double click or a retry after a lost connection returns the first result instead of posting again.
- **Nothing is quietly changed.** A posted entry can't be edited or deleted. A correction is a new entry, and both stay in the journal.
- **Closed means closed.** After you close a month, nothing can be dated in it until an owner reopens it.
- **Payments fit what is owed.** You can't record more than the balance of an invoice or bill, or pay before its date.
- **Orders and shipments aren't billed twice.** With the other apps connected, Ledger refuses to bill more than was ordered or invoice more than was shipped.
- **Two people don't collide.** The checks run again when you post. If someone else already paid, credited or voided the same invoice, you're told instead of posting it twice.
- **The reports prove themselves.** The balance sheet shows both sides, the aging reports compare their total with the account behind it, and any difference is shown.

## The two editions

Both have the same bookkeeping, reports and help, and the same optional [assistant](help/ask-qwen.md).

| | Single-user app | Online edition |
| --- | --- | --- |
| Good for | One person on one computer | A team, an accountant, several companies, or the other apps |
| Sign-in and roles | No | Owner, bookkeeper and read-only accountant, with optional two-step sign-in |
| Companies | One | Up to 20 for each owner, and any number you're invited to |
| Change history | No | Who changed what and when, with before and after |
| Built-in daily backups and restore | No. On Windows, setup adds a separate daily backup | Yes, with each copy checked |
| Emails invoices and statements | No. Download the PDF and attach it | Yes, with an email service |
| Moving in from other software | From files | From files, or by connecting to it once |
| Works with the [other business apps](suite.md) | No | Yes |
| Runs on | Your computer | Your computer or your own server |

The two keep separate books, and there's no way to copy books from one to the other. If you may ever need the right-hand column, start with the online edition. It runs on one computer just as well.

## What runs, and where your data is

Ledger is a small web server written in Python. Your browser shows the pages, and each company's books are one SQLite database file. There is no cloud service behind it, and no build step or framework to keep up to date.

<p><picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/data-dark.svg">
  <img alt="Your browser talks to Ledger, which runs on your computer or server. Ledger keeps a sign-in directory, one books file for each company, attached files and checked backups in its data folder. The other apps read and write a separate shared folder" src="images/data-light.svg">
</picture></p>

| What | Single-user app | Online edition |
| --- | --- | --- |
| Books | `data/ledger.sqlite3` | `data/online/books`, one file for each company |
| Attached files | `data/ledger.files` | Beside each company's books, in a folder ending in `.files` |
| People, roles and sign-ins | None | `data/online/directory.sqlite3` |
| Ledger's own backups | None | `data/online/backups` |
| Forms you haven't saved | `Central Storage Backups/Drafts` in your user profile or home folder, and your browser | The same |

On a server, or with the other apps, the online edition keeps these somewhere else. [Settings](reference.md#settings) lists the choices, and [Security](security.md) covers what leaves the computer.

If you [add the assistant](install.md#add-the-assistant), a program called Ollama runs beside Ledger on the same computer and answers what you type under **Ask Qwen**. It gets that text and nothing from the books.

On a [Windows](server-windows.md) or [Linux](server.md) server, two more programs run beside it: Caddy, which gives your web address its HTTPS certificate, and restic, which encrypts the off-site backups.
