# Reference

The exact rules, for when you need to know precisely what Ledger does. To learn how to do something, start with the [help guides](help/README.md) instead.

- **Pages:** [Journal and accounts](#journal-and-accounts) · [Home](#home) · [Reports](#reports) · [Cash flow](#cash-flow) · [Budgets](#budgets) · [Invoices and bills](#invoices-and-bills) · [Contacts and 1099 totals](#contacts-and-1099-totals) · [Jobs](#jobs) · [Sales tax](#sales-tax) · [Statements](#bank-and-credit-card-statements)
- **Books:** [Corrections](#corrections) · [Closing](#closing-the-books) · [Opening balances](#opening-balances) · [Import](#import) · [Export](#export)
- **Running it:** [Online edition](#online-edition) · [Settings](#settings) · [Commands](#commands) · [Limits](#limits)

## Journal and accounts

- An account has a unique name and a code of 3 to 8 digits. The single-user app starts with 14 accounts. The online edition starts with a list that fits the type of business.
- An entry has a date, a description and at least two lines. Amounts are positive, with up to two decimal places. Each account can be used once. Debits and credits must match before the server accepts the entry.
- **Fill in from Payroll**, in **New entry**, reads the **Journal for Ledger** file that the suite's Payroll makes. It adds up the lines for each account and fills in the form. Nothing is saved until somebody chooses **Post entry**. A payroll that is already in the journal is refused until that entry is reversed. Accountants with read-only access can't use it.
- The chart and the journal first show all dates, including future ones. Posting an entry returns the journal to all dates.
- Search the journal by description, account, amount, date or entry number, such as `rent 1200`. The newest 100 matches show first, and **Show more** adds the next. Printing includes every match.
- Select an account in the chart or **Trial balance** to see its entries.

## Home

Home shows cash, what customers owe you, what you owe vendors and this month's profit. Below that are what needs doing, charts of income, expenses and cash, your largest expenses, and the invoices and bills due next. Select a figure to see what's behind it. New books show the first steps instead.

- The charts cover the last 12 months. Newer books show the months since the first entry, and at least 6.
- **Cash** counts the accounts grouped as cash, with entries dated through today.

## Reports

Reports use the date of each journal entry. Income counts when you issue the invoice and costs when you enter the bill, whether or not they are paid. Accountants call this the accrual basis.

| Report | Starts with | What it includes |
| --- | --- | --- |
| **Balance sheet** | Today | Every posting through the date. Equity includes all profit so far. Select **Cumulative earnings** to see how it was worked out. Owner draws reduce equity |
| **Income statement** | January 1 to today | Income and expenses in the period, including both end dates. Cost of goods sold is an expense. Set **Columns** to **By month** for up to five years side by side, or **By job** |
| **Trial balance** | Today | The debit or credit balance of every account through the date |
| **Journal** | All dates | Every entry in the period |

- Each page remembers its own dates until you reload. Clear a date to leave that end open. **All dates** includes future entries.
- By month, the first and last columns cover only the days in the period.
- **PDF** and **CSV** download the report as shown. A PDF shows negative amounts in parentheses. A CSV uses signed amounts and has a row type column. To add up a CSV yourself, keep only the item rows.
- The reports are unadjusted. Closing entries you write by hand count like any other entry.
- Downloads can hold private descriptions. Keep them somewhere private.

## Cash flow

Cash flow uses the direct method: actual money in and out, grouped by the account on the other side.

- Beginning cash includes opening balances and everything before the start date. Transfers between your own cash accounts, and entries that don't change cash, are left out.
- **Classify accounts** sets the group for each account. A change applies to all dates.

| Group | Starts with |
| --- | --- |
| Cash | Checking, savings and cash on hand |
| Operating | Income, expenses, receivables, payables and the starter credit card |
| Investing | Equipment |
| Financing | Equity and loans |
| Review | New assets and liabilities, until you choose |

- Mark another bank account as Cash, and a loan as Financing. Check that Operating is right for how you use your credit cards.
- An entry with several other accounts in both directions shows its net cash amount under **Needs review**. Totals include it, and stay provisional until you review it.
- A payment on a bill goes through Accounts payable, which counts as Operating. Review those that paid for equipment.
- To see money in and money out separately, record them as separate entries.

## Budgets

- A budget sets how much may go to one account in one period. The account is an expense, or an asset you buy such as inventory or equipment.
- Used is everything posted to the account in the period, including unpaid bills, less voids, credits and reversals. For an asset, only what was bought counts, so using up stock doesn't lower it.
- Going over a budget never blocks an entry.
- With [Purchasing Manager connected](suite.md#what-is-shared-and-what-isnt), each budget can be shared with the other apps. Unticking it, or removing the budget, tells them to stop using it.

## Invoices and bills

**Posting**

- An invoice debits 1100 Accounts receivable and credits the income account on each line. A bill debits the expense or asset account on each line and credits 2000 Accounts payable. The entry is dated the day of issue.
- Invoice numbers are unique across all customers. Two vendors can use the same bill number.
- A quantity can have two decimal places, such as 1.5 hours. A description you've used before fills in its account and last price.
- Posted invoices and bills can't be edited. See [Corrections](#corrections).

**Payments**

- **Receive** and **Record payment** record money that has already moved. Ledger doesn't move it. The date runs from the day of issue through today.
- A payment can be for part of the balance. One payment can cover several invoices or bills of one customer or vendor. Ledger then posts one entry for the total, to match the one line on your bank statement.
- A bill can be paid from a cash account or a credit card. An invoice is paid into a cash account.
- If the payment is already in the journal, choose it under **Payment source** to link it without posting again. The entry must have one cash line and one receivables or payables line, and the amounts must add up to it.
- For a new payment, record it on the invoice or bill first, then match it on **Reconcile**.

**Balances and lists**

- An invoice or bill is overdue the day after it is due. One that is partly paid and late appears under both **Overdue** and **Partial**.
- The totals at the top count everything, whatever the list is filtered to. A warning shows if account 1100 or 2000 differs from what Ledger tracks, such as after a manual entry.
- **Who owes you** and **Who you owe** group balances by how late they are.
- **A/R aging** and **A/P aging** show the same as of any date, include inactive contacts, and compare the total with account 1100 or 2000. The CSV lists each document with its payments, refunds and credits.

**Sending**

- **PDF** shows the invoice with its current balance, or that it's paid or void. **Statement** lists everything one customer still owes. **Business details** adds your name, address and how to pay. The customer's address comes from **Contacts**.
- **Email** needs [an email service](email.md) on the server. Ledger shows when each email was sent. That means the service accepted it, not that anyone opened it. Replies go to the address under **Business details**.

**Attached files**

- PDF, JPEG and PNG files up to 3 MB, with up to 20 on each invoice or bill and 2 GB for each company. Large photos are made smaller first.
- Everyone with access to the company can open them. Accountants can't add or remove them.
- **Remove** takes a file off the invoice or bill, but the file stays in Ledger's folder so that restoring an older backup still works.
- In the online edition, every backup compares each attached file with a fingerprint taken when it was added. A file that is missing or different stops that company's backup until it is attached again. A restore puts back the good copy.

**Repeating**

- A schedule copies the items, prices, sales tax rate and job. One for the 31st uses the last day of shorter months.
- Nothing posts by itself. **Home** says when something is ready, and you review the numbers and dates. If one can't be posted, none are.
- A bill's date stands in for its number until you enter the vendor's.
- After a long gap, each review shows one per schedule until it catches up.
- To change what a schedule covers, stop it, post a new invoice or bill, and repeat that one.

**Estimates**

- An estimate never changes your books. You can edit it until it becomes an invoice.
- **Make invoice** opens a filled-in invoice to check and post. The two are then linked. Voiding the invoice opens the estimate again.
- **Declined** closes an estimate. You can reopen it.

## Contacts and 1099 totals

- Posting an invoice or bill for a new name saves the contact. Payment terms fill in the due date.
- Renaming a contact doesn't change what was already posted.
- An inactive contact can still receive payments. Reactivate it before you post something new.
- **1099 totals** adds up what you paid each vendor marked **Contractor who may need a 1099**, by the date paid, less refunds. Card payments are separate, because the card company reports those. It also lists bank payments that name a contractor but aren't on a bill, and vendors you may have forgotten to mark.
- The amount that calls for a Form 1099-NEC is $2,000 for payments made in 2026, and $600 for earlier years. Forms are due by January 31. Ledger doesn't store tax ID numbers or file the forms. Ask your accountant who needs one.

## Jobs

- Each invoice, bill or entry goes on one job. If a bill covers several, enter one bill for each.
- **Add entries** puts something already posted on a job, including purchases sorted from a bank file.
- Voids, credits and reversals follow what they correct. A repeating invoice or bill keeps its job until the job is finished.
- **Jobs** shows all dates. For one period, open **Income statement** and set **Columns** to **By job**.
- A job is a label. It never changes an account, and you can change it after the books are closed.

## Sales tax

- Add each combined rate you must charge. An invoice uses one rate. Mark each line taxable or not.
- Tax is worked out on the taxable subtotal, with half a cent rounded up, and credited to 2200 Sales tax payable. A customer marked exempt can't be charged tax.
- The report shows sales and tax by rate, by invoice date, whether or not customers have paid. A void counts on the day you void it. Sales entered without an invoice aren't included.
- **Record tax payment** prepares an entry that debits 2200.
- A posted invoice keeps its rate. To change a rate, turn the old one off and add a new one.
- On a bill, include the tax you paid in the price of each item.
- Ledger doesn't look up rates, decide what is taxable, or file returns. Confirm the rules with your state or a tax adviser.

## Bank and credit card statements

**The file**

- CSV, QFX, QBO or OFX, up to 3 MB, as your bank provides it. A [made-up example](../tests/fixtures/bank-example.csv) covers January 2026, from $0.00 to $1,160.25.
- A CSV needs a date, a description and an amount, under the names banks commonly use. The amount can be one signed column, one column with a separate debit or credit column, or two columns. Summary lines above the header are fine, and so is a file without a header.
- Transactions outside the statement dates are left out, so a file for a longer period works. A CSV with only a header means nothing happened.
- Only the transactions are stored, not the file. QFX, QBO and OFX files, and a CSV with a **Transaction ID** column, also catch duplicates between statements.

**The statement**

- Use one complete statement at a time. The next one starts the day after, with the same balance the last one ended on.
- Importing makes a saved draft and doesn't change the journal. **Discard draft** removes it and its matches, and keeps any entries you posted.
- On the first statement, choose **Mark as opening** for earlier entries the bank had already processed. They must add up to the opening balance.
- Each bank line matches one entry with the same amount, or several that add up to it. **Undo** releases them.
- **Sort** records transactions that aren't in Ledger yet, all together or not at all. It suggests the account you used last time for the same business, or an invoice or bill if exactly one has that balance. **Create entry** splits one line between accounts.
- Finishing needs a zero difference, a checked opening balance and no unmatched lines. Whatever is still outstanding carries forward.
- After you finish, nothing new can be posted to that account through the end date. Only the latest statement can be reopened.

**Credit cards**

- Enter both balances as positive amounts owed. Ledger works out whether the file shows charges as positive or negative.
- When you sort a payment to the card, choose the bank account it came from. It is then ready to match on the bank's own statement, so don't record it twice.

## Corrections

| To correct | Choose | What Ledger posts |
| --- | --- | --- |
| A payment | **Undo**, on the invoice or bill | An entry that reverses it. Everything it covered is unpaid again |
| Any other entry | **Reverse**, on **Journal** | An entry with the sides swapped |
| An unpaid invoice or bill | **Void** | A reversing entry on the void date |
| Part or all of an amount | **Credit or refund** | An entry that takes back the income or cost, and its sales tax. If more was paid than is now owed, a second entry for the refund |

- Both the mistake and its correction stay in the journal. **Reconcile** leaves both out once they are dated within the statement.
- An entry that is matched to a statement has to be unmatched first.
- An invoice or bill with payments or credits can't be voided, and neither can one from opening balances.
- Credits show on the invoice, statements and the sales tax report on their own date. They can't be edited.

## Closing the books

- **Journal → Close books** refuses every entry, invoice, bill, payment and void dated on or before the day you pick.
- Only owners can close or reopen, and the change history records both.
- Linking a payment that is already in the journal still works, because it adds no entry. Names, contacts, jobs and cash flow groups can still change.
- Restoring a backup brings back the closed date it was saved with.

## Opening balances

- The date is the last day in the old system. It must be before the first entry in Ledger.
- Copy each balance from that day's trial balance. In the middle of a year, include income and expenses so far.
- List unpaid invoices and bills one by one instead of a receivables or payables balance. Account 3900 holds their other side, and returns to zero.
- If the two sides differ, correct them or choose an equity account for the difference.
- You can undo them until a payment or a bank statement uses them.

## Import

- **Chart of accounts → Import** brings in accounts, balances, customers, vendors, and unpaid invoices and bills. It fills in the opening balances for you to check. It doesn't bring in past transactions, and never changes the other software.
- **Choose files** works with any software that exports CSV. Add a trial balance, and if you like unpaid invoices, unpaid bills, customers and vendors, all for the same day.
- **Connect**, in the online edition, reads the other system once, as of today, then disconnects. [Connections](connections.md) lists the systems and what each one needs first.
- Importing again adds new accounts and contacts. Balances come in once. US dollars only.

## Export

**Chart of accounts → Export** downloads everything as spreadsheets in one ZIP: every entry, account, invoice, bill, payment, credit, contact and bank transaction, with attached files. Anyone with access to the company can do it, and the change history records it. It can't be restored into Ledger. Use a [backup](backups.md) for that.

## Online edition

- A person can own up to 20 companies and be invited to any number.
- Setting up a company asks for the type of business and whether it sells services, products or both, then makes a matching list of accounts. A partnership gets capital and draws accounts for each partner. Reports use the same titles for every type, including nonprofits.
- [Security](security.md) lists what each role can do, and the rules for passwords, sessions and invitations.
- Run one server process for each data folder. On a network, put it behind a proxy that provides HTTPS and passes on the original `Host` header. The [server guides](install.md#on-a-server) set this up.

## Settings

The online edition reads these from environment variables. A Windows server keeps them in `C:\ProgramData\Ledger\settings.env`.

| Variable | Purpose | Default |
| --- | --- | --- |
| `LEDGER_URL` | Public address. Must be `https://` unless it's on this computer | `http://127.0.0.1:8766` |
| `LEDGER_DATA` | Folder for sign-ins and books. Needs a persistent disk | `data/online` |
| `LEDGER_BACKUPS` | Folder for backups. Use a different disk from the books | `backups`, inside `LEDGER_DATA` |
| `LEDGER_DATA_ROOT` | Folder shared with [the other apps](suite.md). Books go in `ledger` inside it, and backups in `snapshots/ledger`. `LEDGER_DATA` and `LEDGER_BACKUPS` win when set | None |
| `LEDGER_SIGNUP` | `invite` accepts new accounts only with an invitation link | `open` |
| `LEDGER_HOST`, `PORT` | Listening address | `127.0.0.1`, `8766` |
| `LEDGER_<SYSTEM>_ID`, `LEDGER_<SYSTEM>_SECRET` | App keys for [connections](connections.md) | None |
| `LEDGER_MAIL_HOST`, `LEDGER_MAIL_USER`, `LEDGER_MAIL_PASSWORD`, `LEDGER_MAIL_FROM` | An [email service](email.md). Set all four | None |
| `LEDGER_MAIL_PORT`, `LEDGER_MAIL_DAILY` | Its port, and the most emails Ledger sends in any 24 hours. One company can send up to 50 of them | `587`, `100` |
| `LEDGER_PROXY` | Address of the HTTPS proxy whose `X-Forwarded-For` is trusted for sign-in limits | None |
| `SUITE_QWEN_MODEL` | The model behind [Ask Qwen](help/ask-qwen.md): `qwen4:latest`, `qwen2.5-coder:latest`, or `off` for no answers. The single-user app reads this one too | `qwen4:latest` |
| `CENTRAL_BACKUP_ON_START` | `0` skips setting up and asking for the shared Windows backup, such as for testing | On, in Windows |

`LEDGER_DATA_ROOT` must be a full path on this computer's own disk. Ledger refuses to start if it is inside a Dropbox, OneDrive or Google Drive folder. It also refuses to start empty while books are still in `data/online`: stop Ledger, back up, move the contents of `data/online` into `ledger`, and start again. An optional `site.json` there names the business, currency and time zone. Ledger refuses one that breaks [the shared rules](alignment/data-root.md).

## Commands

Run these on the computer that holds the books, with the same settings as Ledger. On a Windows server use `.\ledger`, and in Docker use `docker compose exec ledger python src/online.py`. Elsewhere use the Python in `.venv` with `src/online.py`.

| Command | What it does |
| --- | --- |
| `--open` | Starts Ledger and opens it in the browser |
| `add-user EMAIL NAME` | Creates an account and prints a one-time link to choose a password |
| `reset-password EMAIL` | Prints a one-time link to choose a new password |
| `turn-off-two-step EMAIL` | For someone who lost both their phone and their recovery codes. It also signs them out everywhere |
| `connect-purchasing COMPANY` | Chooses the company that reads Purchasing Manager's orders |
| `connect-shipping COMPANY` | Chooses the company that shares customers and reads shipments |
| `test-email ADDRESS` | Sends one email, to check the settings |
| `back-up` | Backs up everything that changed, now |
| `recover` | Rebuilds an empty data folder from the newest backups, and lists anything too damaged to bring back |

## Limits

| What | Limit |
| --- | --- |
| Currency | US dollars only |
| Bank or card file | 3 MB |
| Attached file | 3 MB each, 20 on each invoice or bill, 2 GB for each company |
| Import | 1,000 accounts, 5,000 new contacts, 1,000 unpaid invoices and bills |
| Income statement by month | 5 years |
| Companies one person can own | 20 |
| Emails in any 24 hours | 100 for the server, 50 for one company |
| Question for [Ask Qwen](help/ask-qwen.md) | 800 characters, with an excerpt of 2,400. One question at a time, for everyone together |
| Backups kept | 35 daily, 12 monthly, 20 made by hand, 20 from before a restore |

Ledger doesn't do payroll, inventory quantities, more than one currency, time tracking, or tax filing.
