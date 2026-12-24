# Questions and answers

- **Before you choose:** [Who is it for?](#who-is-ledger-for) · [What doesn't it do?](#what-doesnt-it-do) · [Can I try it first?](#can-i-try-it-with-made-up-books) · [Is it finished?](#is-it-finished)
- **Your data:** [Where is it?](#where-is-my-data) · [Do I need the internet?](#do-i-need-the-internet) · [Does it connect to my bank?](#does-it-connect-to-my-bank) · [Does it use AI?](#does-ledger-use-ai) · [Can I leave?](#can-i-leave-later)
- **Working together:** [Several people?](#can-more-than-one-person-use-it) · [My accountant?](#can-my-accountant-use-it) · [From my phone?](#does-it-work-on-a-phone) · [Several businesses?](#can-i-keep-books-for-more-than-one-business)
- **Bookkeeping:** [Do I need to know accounting?](#do-i-need-to-know-accounting) · [Cash or accrual?](#is-it-cash-or-accrual) · [Can I move in from QuickBooks?](#can-i-move-in-from-quickbooks-or-another-program) · [What if I make a mistake?](#what-if-i-make-a-mistake)

## Before you choose

### Who is Ledger for?

Small businesses and nonprofits that keep their books in US dollars: services, shops, makers, trades and farms. It fits people who want proper books, with an accountant able to check them, without putting them in someone else's cloud.

### What doesn't it do?

It doesn't work out pay, count stock, track time, handle other currencies, move money, look up sales tax rates or file taxes. For payroll, use the suite's [Payroll](suite.md#payroll), whose file fills in the entry for each payday, or a payroll service whose totals you post yourself. Stock, orders and shipping are what [the other business apps](suite.md) are for.

### Can I try it with made-up books?

Yes. [The demo](install.md#try-the-demo) opens two years of books for a made-up furniture maker. Change anything. It's deleted when you stop it.

### Is it finished?

It keeps complete books today, and automatic tests cover every part. Some things haven't been tried in real life yet, such as each bank's real files. [Status](status.md) lists what has been tested and what hasn't, so you can decide.

## Your data

### Where is my data?

On your computer or your own server, in the `data` folder. Nobody else can see it unless you give them access or a copy. [How Ledger works](how-it-works.md#what-runs-and-where-your-data-is) shows each file.

### Do I need the internet?

Only to install it, and for things that use the internet by nature: email, reading your old accounting system once, and letting people sign in from elsewhere. Everyday bookkeeping works offline, and so does the optional assistant once its model is downloaded.

### Does it connect to my bank?

No. You download a file from your bank's website and Ledger reads it. You never give Ledger a bank password, and it can't move money.

### Does Ledger use AI?

Only if you want it to. [Ask Qwen](help/ask-qwen.md) is an optional assistant that explains bookkeeping. It runs on your own computer, and it sees only what you type or select for it. It can't open your books, post anything or send anything. To use it, somebody has to [add it](install.md#add-the-assistant) first. Everything else in Ledger is ordinary arithmetic and rules, with no AI in it.

### Can I leave later?

Yes. **Chart of accounts → Export** saves everything as spreadsheets that any program can open, with your attached files. [Uninstall](uninstall.md) covers the rest.

### Is it encrypted?

The connection to a server is. The files on the disk aren't, so turn on disk encryption. [Security](security.md) has the full picture.

## Working together

### Can more than one person use it?

Yes, with the online edition. Each person has their own sign-in and role, and the change history shows who did what. For people in different places, run it on [a server](install.md#on-a-server).

### Can my accountant use it?

Yes. Invite them as **Accountant (read-only)**. They can see and download everything and change nothing. Or send them the PDF reports, or the export.

### Does it work on a phone?

The pages fit a phone's screen. To reach Ledger from a phone, it has to run on [a server](install.md#on-a-server), because a copy on your computer only answers on that computer.

### Can I keep books for more than one business?

Yes, in the online edition. Each business has its own books, people and backups. The single-user app holds one.

## Bookkeeping

### Do I need to know accounting?

No. You enter invoices, bills and bank transactions, and Ledger posts the debits and credits. [Words to know](help/words.md) explains the terms on the reports. An accountant is still worth having for your first month and at tax time.

### Is it cash or accrual?

The income statement is on the accrual basis: income counts when you send the invoice, and costs when you enter the bill. **Cash flow** shows the money that actually came in and went out. There is no cash-basis income statement, so ask your accountant if you file taxes that way.

### Can I move in from QuickBooks or another program?

Yes. Ledger brings in your accounts, balances, customers, vendors, and unpaid invoices and bills, from files that almost any program can export. It can also read several online systems directly, though those connections haven't been tried with real accounts yet. Past transactions stay in the old program, so keep a copy of it. See [Moving in](help/moving-in.md).

### What if I make a mistake?

You cancel the wrong entry and post the right one, and both stay on record. [Fixing mistakes](help/fixing-mistakes.md) lists what to do for each kind. An owner can also return the books to an earlier day from a backup.

### Can I change or delete old entries?

No, and that is on purpose. It is what lets you, your accountant and anyone else trust the books. You can also close each month, so nothing new can be dated in it.
