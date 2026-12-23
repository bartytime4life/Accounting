# Ledger

USD bookkeeping for small businesses. Run it for one person on one computer, or as the **online edition** with sign-in, several companies and a role for each person. Requires Python 3.11+ with SQLite and a modern browser. PDF downloads use ReportLab.

## Run

On Windows, download the ZIP from the repository page. Right-click it, choose **Properties** and tick **Unblock** if it's there, then extract it. Run **Install.cmd** to set up backups and install missing packages in **.venv**. Start Ledger with **Launch.cmd** or use **Launch.cmd online** for the online edition, which opens in your browser. If `LEDGER_DATA_ROOT` is set, **Launch.cmd** and the Start menu open the online edition, because only it works with [the other apps](#the-other-apps). Use **Launch.cmd single** for the single-user app and its own books. Each command checks requirements.txt before starting, including ReportLab for PDF exports and Waitress for the online server. The first installation needs internet access for missing packages.

For manual setup, run the first two commands once and the last command each time you start Ledger.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe src/app.py
```

Open [Ledger](http://127.0.0.1:8765/). Use Ctrl+C in that terminal to stop the server.

## Home

**Home** opens first. It shows cash, what customers owe you, what you owe vendors and this month's profit, then what needs doing: bank transactions to sort, repeating invoices to post, and overdue invoices and bills. Select a figure to see the page behind it. New books show the first steps instead.

## Record and review transactions

1. Review the 14 starter accounts. Use **Add account** for a unique name and a 3–8 digit code.
2. Choose **New entry**, confirm the date and describe the transaction.
3. Enter positive amounts with up to two decimal places. Use each account once. Choose **Add line** for splits. Debits and credits must match before the server accepts the entry.
4. Review the **Journal**. Select an account in the chart or **Trial balance** to inspect its entries. The chart and journal initially include all dates, including future entries.

Posted entries cannot be edited in the app. To reverse a mistake, create a new entry referencing the original number and swap its debits and credits. Then post the corrected entry.

## Reports

- **Balance sheet** includes every posting through the selected date. Equity includes the net balance of equity accounts plus cumulative revenue less expenses. Select **Cumulative earnings** to see the calculation. Owner draws reduce equity.
- **Income statement** defaults to January 1 through today. It includes revenue and expenses within the selected period, including both endpoints. Cost of goods sold is included in expenses. Parentheses indicate negative amounts. Set **Columns** to **By month** to see each month side by side with a total, for up to five years. The first or last month covers only the days in the period. **CSV** downloads the same table, and accounts with no activity are left out.
- **Trial balance** shows debit and credit balances through the selected date. Both this report and the balance sheet default to today.
- **Journal** supports the same date ranges as the income statement. Posting an entry returns the journal to all dates. Search by description, account, amount, date or entry number, such as `rent 1200`. The newest 100 entries show first, and **Show more** adds the next. Printing includes every entry that matches.

Dates use the journal entry date. Each tab remembers its own selection until reload. Clear a date for an open boundary. **All dates** includes future postings. Select an account to inspect matching journal entries. These are unadjusted reports. Manual closing entries affect the reported period like any other posting.

## Budgets

**Budgets** sets how much may go to one account in one period, and shows how much is used and left. Choose an expense account, or an asset you buy such as inventory or equipment. Used is everything posted to the account in the period, including unpaid bills, less voids, credits and reversals. An asset counts only what was bought, so using up stock doesn't lower it. Going over a budget never blocks an entry.

In the online edition, when [Purchasing Manager is connected](#bills-for-orders-in-purchasing-manager), each budget has **Share with Production Demand Desk and the other apps**. It is off until you tick it. The desk can then use the budget as its purchasing budget. The account, dates and amount go to `outbox/ledger` in the shared folder, where anyone who can open the folder can read them. What was spent is not shared. Each shared budget keeps a number such as `BUD-0001`. Unticking or removing it tells the other apps to stop using it.

## Cash flow and exports

**Cash flow** uses the direct method. Beginning cash includes entries before the start date and any opening balances. Each in-period cash receipt or payment is grouped by the offsetting account. Select a line to inspect the full entry. Internal transfers and entries without a net change in cash are omitted. Record separate transactions separately to preserve gross receipts and payments.

Use **Classify accounts** to check the mapping before relying on a statement. Changes apply to all dates. Checking and cash on hand default to Cash, equipment to Investing, and equity to Financing. Revenue, expenses, receivables, payables and the starter credit card default to Operating. Check credit card treatment against actual use. New assets and liabilities default to Review. Mark additional bank accounts as Cash and loans as Financing. Mixed entries with opposing noncash lines appear at their net cash amount under Needs review. Totals include those entries and remain provisional until reviewed.

Select **PDF** or **CSV** on the trial balance, balance sheet, income statement or cash flow tab. The download uses the displayed period. PDF shows negative amounts in parentheses. CSV uses signed USD decimals and a row type column. Filter to item rows before summing transaction detail and exclude reconciliation rows. Exports can contain private journal descriptions. Store them outside version control.

## Opening balances

Use **Chart of accounts → Opening balances** when a business already has records elsewhere.

1. Choose the last day covered by the old system. It must come before the first entry in Ledger.
2. Copy each balance from that day's trial balance into Debit or Credit. Mid-year, include income and expenses so far.
3. List each unpaid invoice and bill instead of a receivables or payables balance. Later payments can then be recorded against them.
4. If debits and credits differ, correct them or choose an equity account for the difference.

Account 3900 holds the other side of the unpaid items and returns to zero. **Opening balances** also offers an undo until a payment or bank reconciliation uses them.

## Import from other accounting software

**Chart of accounts → Import** brings in accounts, balances, customers, vendors, and unpaid invoices and bills. It fills in the opening balances screen for you to check and post. It doesn't bring in past transactions, and it never changes the other software.

- **From files** works with any software that exports CSV. Add a trial balance, and optionally unpaid invoices, unpaid bills, customers and vendors, all for the same day.
- **By connecting** (online edition) reads the other system once, as of today, then disconnects. Ledger keeps the access key in memory for up to ten minutes and never saves it. Odoo Online needs only an API key. QuickBooks Online, Xero, FreshBooks, Wave, Zoho Books, Sage Accounting, NetSuite and Business Central first need a free or paid developer registration. See [connections](docs/connections.md). QuickBooks Desktop uses files.

Importing again later adds new accounts and contacts. Balances come in once. US dollars only.

## Export everything

On **Chart of accounts**, choose **Export** to download the whole set of books as spreadsheets in one ZIP file: every entry, account, invoice, bill, payment, credit, contact and bank transaction, along with attached receipts. Give it to an accountant, or use it to move to another system. Anyone with access to the company can export, including accountants, and the change history records it. An export can't be restored into Ledger. Use a backup for that.

## Invoices and bills

- **Invoices** tracks customer receivables. Post an invoice to debit 1100 Accounts receivable and credit the revenue accounts selected on its items. Invoice numbers are unique across customers.
- **Bills** tracks vendor payables. Post a bill to debit the selected expense or noncash asset accounts and credit 2000 Accounts payable. Different vendors can use the same bill number.
- Enter a customer or vendor name, document number, issue and due dates, descriptions, quantities and USD unit prices. A quantity can have two decimal places, such as 1.5 hours. Choosing a description you've used before fills in its account and last price. Select an existing name from the suggestions to keep spelling consistent. Review before posting. The app records the transaction on the issue date and does not edit posted documents.
- Select **Receive** or **Record payment** for a partial or full payment. Choose a cash account, or a credit card for a bill, and the date, amount and optional reference. Cash accounts are configured in **Cash flow → Classify accounts**. Receipts debit cash and credit 1100. Bill payments debit 2000 and credit cash. This records money already moved outside Ledger. Payment dates run from the issue date through today.
- One payment for several invoices or bills? Tick each one it covers. Each takes its full balance unless you change the amount. You can also start from **Who owes you** or **Who you owe**. Ledger posts one entry for the total, so it matches the one line on your bank statement. A payment covers one customer or one vendor. If one was entered wrong, open the invoice or bill and choose **Undo** beside the payment.
- Already recorded the payment? Select the existing journal entry under **Payment source** to link it without posting again. Eligible entries have one cash line and one corresponding receivables or payables line and must fit what that customer or vendor has outstanding. Amounts are filled in for you and must add up to the entry. Verify the party and reference before linking. For a new payment, post it here first and then match it in **Reconcile**.
- Select a number to view items, payments and linked journal entries. Totals include all posted documents and payments, independent of the list filters. A remaining balance is overdue after the due date. A partly paid overdue document appears in both Overdue and Partial filters. A warning shows any net difference from the control account, including manual journal activity.
- In **Invoices → A/R aging** or **Bills → A/P aging**, choose a date to see balances by contact and days past due. Select a name to see the documents outstanding on that date. The report includes inactive contacts and compares the total with account 1100 or 2000. Download a PDF summary or a CSV with document amounts, payments net of refunds, and credits.
- Choose **Who owes you** or **Who you owe** to see each balance by how late it is. Select a name to see its unpaid items. **↓ Statement** makes a PDF of everything one customer still owes, to attach to an email.
- To send an invoice, select its number and choose **↓ PDF**, then attach the file to an email. It shows the current balance, or that the invoice is paid or void. Add your name, address and how to pay once under **Business details**. The customer's address comes from **Contacts**. In the online edition, **Email** sends the PDF for you when the server has an email service set up. It's also on estimates, and on **Who owes you** for statements. Replies go to the email under **Business details**, and Ledger shows when each one was sent. That means the email service accepted it, not that the customer opened it.
- Cash flow classifications follow the offsetting account. Review payments through 2000 for equipment or other nonoperating purchases because 2000 defaults to Operating.

### The other apps

Ledger works on its own. It can also share one folder with the other apps on the same computer, so nothing is entered twice. It never opens their databases.

| App | What passes between it and Ledger |
| --- | --- |
| [Sales](https://github.com/bartytime4life/Sales) | Sales reads Ledger's customers. Its orders reach Ledger through Production Demand Desk, with their price and order number |
| [Production Demand Desk](https://github.com/bartytime4life/production-demand-desk) | Ledger reads each sale and its price. The desk reads Ledger's customers |
| [Shipping & Receiving](https://github.com/bartytime4life/bartytime4life-Shipping---Receiving) | Ledger creates [invoices from shipments](#invoices-for-shipments-from-shipping--receiving) and credits for returns. Shipping reads Ledger's customers |
| [Purchasing Manager](https://github.com/bartytime4life/purchasing-manager) | Ledger enters [bills from orders](#bills-for-orders-in-purchasing-manager). Purchasing shows which are billed and paid |
| [Operations](https://github.com/bartytime4life/Operations) | Operations checks Ledger's bills and payments for these orders against what was ordered and received. Customer invoices stay in Ledger |

On your own Windows server, [one command](docs/server-windows.md#connect-the-other-apps) connects the folder. The Docker setup for Linux doesn't include it yet. [The shared rules](docs/alignment/README.md) describe the files.

### Bills for orders in Purchasing Manager

With the online edition and Purchasing Manager on one computer, Ledger can read its orders and enter bills from them.

1. Give both apps the same shared folder: set `LEDGER_DATA_ROOT` here and `PURCHASING_DATA_ROOT` there, with a `site.json` in the folder. Restart both.
2. An owner opens **Settings → Purchasing Manager** and chooses **Read orders**. If this Ledger has more than one company, whoever runs it chooses instead, with `online.py connect-purchasing COMPANY`. One company reads the orders, and everyone with access to it can see them.
3. **Bills → Orders** lists orders sent to vendors, with what was ordered, received and billed. **To bill** means something arrived that isn't on a bill yet.
4. Choose **Enter bill**. The form starts with what arrived. Check it against the vendor's bill, add shipping or other charges, choose the accounts and post. Each line notes when the quantity is more than has arrived or the price differs from the order. Those are warnings.

Ledger refuses to bill more than was ordered. Voiding a bill frees its lines, but a credit doesn't. The first bill links the vendor here to the vendor there by number, so either name can change later. If the vendor is already in Ledger under another name, choose that name on the first bill.

A bill for an order waits for its goods. Until everything on it has arrived, Bills shows **Awaiting delivery**, and recording a payment needs **Pay before delivery** ticked, as for a deposit. The journal then says the payment was made before delivery. What arrived counts toward the oldest bill first, and items the vendor credited are no longer waited for. If Ledger can't read the order, it asks for the same tick. A payment already in the journal or on a bank statement is never held, because that money has moved.

Ledger is where vendor bills and payments are kept. It shares the bills for these orders in `outbox/ledger`, with their amounts and whether they are paid, so Purchasing Manager can show which orders are billed and paid. It also shares each payment on those bills, with its date, amount and account code, so Operations can check payments against bills. A payment you undo is shared as void. Bills without an order, and their payments, are not shared. A change is shared as soon as it is saved, and a delivery that changes a bill's status within a minute. If the files can't be written, or one was changed, **Settings → Purchasing Manager** says why. Nothing in the books depends on them.

Ledger only reads Purchasing Manager's files. It refuses a file that is missing, altered or out of order, shows a warning above the orders, and leaves out later changes of that kind until the file is fixed.

### Invoices for shipments from Shipping & Receiving

With the online edition, Shipping & Receiving and Production Demand Desk on one computer, Ledger can create invoices from what was shipped.

1. Give the apps the same shared folder, as above.
2. An owner opens **Settings → Shipping & Receiving** and chooses **Share customers and read shipments**. If this Ledger has more than one company, whoever runs it chooses instead, with `online.py connect-shipping COMPANY`.
3. **Invoices → Shipments** lists what left and how much of it is on an invoice. Choose **Create invoice**. The form starts with the units not invoiced yet. Check each price, choose the account and sales tax, and post.

Ledger fills in prices from confirmed or fulfilled sales in Production Demand Desk. If the sale is missing, the item or stock source differs, or the sale names a different customer, Ledger flags that line and leaves its price blank. Check the original order and enter the agreed price yourself. The shipment shows an order number only when the matching sales provide a single reference.

Sharing puts the name, address, payment terms and active status of every customer in `outbox/ledger` in that folder, so anyone who can open the folder can read them. Emails, phone numbers and balances are not shared. **Stop sharing** ends new updates, but what was shared stays in the folder.

Each customer gets a permanent number such as `CUS-0001`. The other apps use it instead of the name, so a customer can be renamed at any time. Numbers are never given to someone else, even after a backup is restored.

Ledger refuses to invoice more than was shipped. Voiding an invoice frees its units.

When Shipping & Receiving records that a customer sent goods back, units not invoiced yet drop off the invoice. Units already invoiced show as **To credit**. **Credit return** fills in each returned quantity at the original invoice price, up to the remaining amount on that item. A credit entered from the invoice itself doesn't count for the shipment.

If a shipment spans several eligible invoices, choose the invoice that covers the return. Check the item, unit price and remaining value before posting. Ledger updates the remaining units after each credit. Fully credited items are skipped. To adjust a separate charge such as freight, open **Credit or refund** on the invoice.

Ledger checks the quantities again when you post. If somebody else credited the return or the shipment changed while you had a form open, reload and check the remaining units. If a return is cancelled after you credited it, the affected units become available to invoice again. If Ledger can't read the shipping files, resolve the warning before posting a linked invoice or return credit.

**Check returns** means a return refers to a different shipment line, item or sale, or the total sent back exceeds the quantity shipped. Correct the return in Shipping & Receiving and reload. Other shipments stay available.

One shipment can have some items to invoice and others to credit. Both actions appear together. **No invoice or credit needed** closes both balances with one reason. If only one side needs a waiver, post the other first and then close the remaining balance.

A shipment with no invoice after five days shows how long ago it left. Use **No invoice needed** or **No credit needed** for samples, replacements under warranty and the like. Give a reason. The shipment opens again if more comes back or the invoice is voided.

If a shipment is cancelled after it was invoiced, the list says so and you void the invoice. If the shared folder can't be written, bookkeeping continues and Settings says why.

### Receipts

Open a bill or invoice and choose a file under **Attach receipts**. PDF, JPEG and PNG files up to 3 MB work, with up to 20 on each bill or invoice and 2 GB for each company. Large photos are made smaller first. Click a file to view it. Everyone with access to the company can view files, and accountants can't change them.

**Remove** takes a file off the bill, but the file itself stays in Ledger's folder so that restoring a backup still works. Backups keep one copy of each file. A backup downloaded from Settings holds the books without the files, so use **Export** to get those.

### Repeating invoices and bills

1. Open an invoice, or a bill such as rent, and choose **Repeat**. Pick how often, the next date, when payment is due and an optional last date. The copy keeps the items, prices and sales tax rate. A schedule for the 31st uses the last day of shorter months.
2. When one is due, **Home** and the **Invoices** or **Bills** page show that it's ready. Choose **Review**, check the suggested numbers and dates, and post them together. A bill's date stands in for its number until you enter the vendor's. If one can't be posted, none are. Nothing posts on its own.
3. Choose **Repeating** to see every schedule, skip the next one or stop. After a long gap, each review shows one per schedule until it catches up. To change what one covers, stop it, post a new one and repeat that.

### Estimates

1. On **Invoices**, choose **Estimates**, then **New estimate**. List the work and prices as on an invoice, with an optional date it's valid until. An estimate doesn't change your books.
2. **PDF** downloads a copy to send. You can edit an estimate until it becomes an invoice.
3. When the customer accepts, choose **Make invoice**. Check the number, dates and items, change anything that's different, and post it. The estimate then links to its invoice. Voiding that invoice opens the estimate again.
4. If the customer says no, choose **Declined**. You can reopen it later.

## Customers, vendors and mistakes

- **Contacts** lists customers and vendors with what each one owes or is owed. Posting an invoice or bill for a new name also saves it. Payment terms fill in the due date. Renaming a contact does not change documents already posted. Inactive contacts can still receive payments on existing documents. Reactivate them before posting new invoices or bills.
- **1099 totals**, under Contacts, adds up what you paid each contractor in a year, for the Form 1099-NEC due by January 31. Tick **Contractor who may need a 1099** on each vendor it applies to. It counts payments recorded on bills by the date paid, less refunds, and shows card payments separately because the card company reports those. It also lists bank payments that name a contractor but aren't on a bill, and vendors you paid enough that you may have missed. The amount that calls for a form is $2,000 for payments made in 2026 and $600 for earlier years. Ledger doesn't store tax ID numbers or file the forms. Check with your accountant about who needs one.
- To correct a payment, open the invoice or bill and choose **Undo** beside it. Ledger posts an entry that reverses the payment, and everything it covered is unpaid again. To correct another entry, choose **Reverse** beside it in the **Journal**, then post the right one. Both the mistake and its reversal stay in the journal, and **Reconcile** leaves them out once both are dated within the statement. An entry already matched to a bank statement has to be unmatched first.
- To correct an unpaid invoice or bill, open it and choose **Void**. This posts a reversing entry on the void date and keeps both entries. Documents with payments or credits and documents from opening balances cannot be voided.
- To take part or all of an amount off an invoice or bill, open it and choose **Credit or refund**. Tick the items and enter how much to credit. Ledger works out the sales tax, reverses the income or cost, and lowers the balance. If the credit is more than what is still unpaid, the rest was already paid, so Ledger also posts a refund from the cash account you choose. The refund is its own entry, so it matches your bank statement. Credits show on the invoice PDF, statements and the sales tax report on the credit's own date. They can't be edited.

## Jobs

A job shows what one piece of work earned, such as a kitchen remodel or an event.

1. Open **Contacts → Jobs** and add one, with its customer if you like.
2. Choose the job when you post an invoice or bill. For anything already posted, including card purchases sorted from a bank file, select the job's name and choose **Add entries**. **Remove** takes one off.
3. **Jobs** shows income, costs and profit for all dates. For one period, open **Income statement** and set **Columns** to **By job**.

Each invoice, bill or entry goes on one job. If a bill covers several, enter it as one bill for each. Voids, credits and reversals follow what they correct, and a repeating invoice or bill keeps its job until the job is finished. Jobs are labels, so they never change your accounts and can be changed after the books are closed.

## Close a finished month or year

Choose **Journal → Close books** and pick the last day that is finished. Ledger then refuses every entry, invoice, bill, payment and void dated on or before it. To correct something from a closed period, date the correction later, or have an owner reopen the books. Linking an invoice or bill to a payment already in the journal still works, because it adds no entry. Only owners can close or reopen, and the change history records both. Names, contacts and cash flow classifications can still change. Restoring a backup brings back the closed date it was saved with.

## Sales tax

1. Open **Sales tax** and add each combined rate you must charge. Ledger does not look up rates, decide what is taxable, charge several rates on one invoice or file returns. Confirm the rules with your state or a tax adviser.
2. On an invoice, choose the rate and mark each item taxable or not. Tax is calculated on the taxable subtotal, with half a cent rounded up, and credited to 2200 Sales tax payable. Customers marked exempt cannot be charged tax.
3. The report shows sales and tax by rate, using invoice dates whether or not customers have paid. Voids are subtracted on the void date. Sales entered without an invoice are not included.
4. **Record tax payment** prepares an entry that debits 2200. Choose the bank account and confirm the amount and date.

A posted invoice keeps its rate. To change a rate, turn off the old one and add a new one. For bills, include tax you paid in the item's price.

## Bank and credit card reconciliation

1. Open **Reconcile**, choose the bank or credit card account and enter the statement dates and opening and ending balances. Use one complete statement per period. The next statement must start on the following day and carry forward the ending balance.
2. Choose the file your bank lets you download, as it is: CSV, QFX, QBO or OFX, up to 3 MB. Transactions outside the statement dates are left out, so a file that covers more than one month works. Pick whether dates put the month or the day first. A [fictional example](tests/fixtures/bank-example.csv) covers January 2026, starting at $0.00 and ending at $1,160.25.
3. A CSV needs a date, a description and an amount, under the names banks commonly use. The amount can be one column, with withdrawals negative or a separate column that says debit or credit, or two columns for withdrawals and deposits. Summary lines above the header and files without a header also work. QFX, QBO and OFX files, and a CSV with **Transaction ID**, also detect duplicates across statements. Only the transactions are stored, not the file. A header-only CSV represents no activity.
4. Preview the rows and verify the account, dates, signs and any repeated payments. If the total doesn't fit the balances, check the dates and balances you entered first. Import creates a saved draft without changing the journal. Discard a mistaken draft to reimport. This removes its matches and bank rows while retaining journal entries.
5. For the first statement, mark earlier ledger entries already cleared as opening items. Their net must equal the opening balance. Leave uncleared items available for matching. Match each bank transaction to one posting with the same signed amount. Check the date and description, especially when several candidates have the same amount. Use **Undo** to correct a match. If one bank line covers several entries, such as checks deposited together or a card payout less its fee, choose **Match several** and tick them. They must add up to the bank amount. **Undo** releases them all.
6. To record transactions that aren't in Ledger yet, choose **Sort**. Pick an account for each one, or the unpaid invoice or bill it pays, then record them all together. If one can't be recorded, none are. Ledger suggests the account you used last time for the same business, and an invoice or bill when only one has that exact balance. Check the suggestions before you record. Choosing an account fills in others from the same business. To split one between accounts, **Create entry** prefills the date, description and amount. Verify the entry, choose the other account, post and match. Journal postings survive discarding a statement.
7. Verify that remaining outstanding items are genuine timing differences. Adjusted bank balance equals statement ending plus outstanding deposits less outstanding payments. The difference is statement ending less cleared ledger. Finishing requires a zero difference, verified opening and no unmatched bank transactions. Outstanding items carry forward. Finished statements prevent new entries on that account through their end date. Reopen the latest statement to correct it.

**Credit cards** work the same way. Enter the previous and new balance as positive amounts owed. Card files show charges as either positive or negative, and Ledger uses whichever fits the two balances. Charges then show as negative. When you sort a payment to the card, choose the bank account it came from. That payment is then ready to match when you reconcile the bank account, so don't record it twice. A bill can be paid with a card, under **Record payment**.

## Online edition

Try it on one computer with `.\.venv\Scripts\python.exe src/online.py`, then open <http://127.0.0.1:8766/>. Create an account and add a company. The single-user app and its `data/ledger.sqlite3` are separate and unchanged.

- **Companies** each have their own database file. A person sees only the companies they created or were invited to.
- **Setup** asks for the type of business and whether it provides services, products or both, then creates matching starter accounts. Partnerships get capital and draws accounts for each partner. Reports use the same titles for every type, including nonprofits.
- **Owners** manage people and backups. **Bookkeepers** post, import and reconcile. **Accountants** view and export without changing anything. The server enforces roles on every request.
- **Two-step sign-in** uses codes from an authenticator app, with ten one-time recovery codes. People turn it on under **All companies**. An owner can require it for a company under **Settings**, which blocks that company's books until the person sets it up.
- **Invitations** are links created under **Settings**. With an [email service](docs/email.md) set up, Ledger emails the link when you enter an email address. A link works once, for whoever opens it, and expires after 7 days.
- **Change history** records the person, time and before and after values of every change to the books, in the same transaction as the change. It cannot be edited in Ledger and survives a restore.
- **Backups** run daily for books that changed. Each copy must open, pass an integrity check and balance. Ledger keeps 35 daily copies and the first of each of 12 months. An owner can download or restore one. Restoring first saves the current books.

### Settings

| Variable | Purpose | Default |
| --- | --- | --- |
| `LEDGER_URL` | Public address. Must be `https://` unless on this computer | `http://127.0.0.1:8766` |
| `LEDGER_DATA` | Folder for sign-ins and books. Needs a persistent disk | `data/online` |
| `LEDGER_BACKUPS` | Folder for backups. Use a different disk from the books | `backups` inside `LEDGER_DATA` |
| `LEDGER_DATA_ROOT` | Folder shared with [the other apps](#the-other-apps). Books go in `ledger` inside it and backups in `snapshots/ledger`. `LEDGER_DATA` and `LEDGER_BACKUPS` win when set | none |
| `LEDGER_SIGNUP` | `invite` accepts new accounts only with an invitation link | `open` |
| `LEDGER_HOST`, `PORT` | Listening address | `127.0.0.1`, `8766` |
| `LEDGER_<SYSTEM>_ID`, `LEDGER_<SYSTEM>_SECRET` | App keys for [connections](docs/connections.md) | none |
| `LEDGER_MAIL_HOST`, `LEDGER_MAIL_USER`, `LEDGER_MAIL_PASSWORD`, `LEDGER_MAIL_FROM` | An [email service](docs/email.md) for sending invoices. Set all four | none |
| `LEDGER_MAIL_PORT`, `LEDGER_MAIL_DAILY` | Its port, and the most emails Ledger sends in any 24 hours. One company can send up to 50 of them | `587`, `100` |
| `LEDGER_PROXY` | Address of the HTTPS proxy, whose `X-Forwarded-For` is trusted for sign-in limits | none |

`LEDGER_DATA_ROOT` must be a full path on the computer's own disk. Ledger refuses to start if it is inside a Dropbox, OneDrive or Google Drive folder, because syncing live books can damage them. It also refuses to start empty while books are still in `data/online`: stop Ledger, back up, move the contents of `data/online` into the `ledger` folder, then start again. An optional `site.json` there names the site, currency and time zone, and Ledger refuses one that breaks the shared rules. See [docs/alignment/data-root.md](docs/alignment/data-root.md). When Ledger runs beside those two modules, use this online edition, which has sign-in, change history and backups.

To run it on your own server with HTTPS, follow the guide for [Windows](docs/server-windows.md) or [Linux](docs/server.md).

Run one server process per data folder, behind a proxy that provides HTTPS and passes the original `Host` header. On the server, with the same settings, `online.py add-user EMAIL NAME` creates an account, `online.py reset-password EMAIL` helps someone who forgot their password when email isn't set up, `online.py turn-off-two-step EMAIL` helps someone who lost both their phone and recovery codes, `online.py connect-purchasing COMPANY` chooses the company that reads Purchasing Manager's orders, `online.py test-email ADDRESS` checks the email settings, and `online.py back-up` makes a backup now. The first two print a one-time link to send to that person.

Not included yet: checking that people own the email address they sign up with. Ledger does not encrypt its files, so use an encrypted disk. `online.py recover` rebuilds an empty data folder from the newest backups.

## Storage and limitations

This section describes the single-user app. The server listens only on 127.0.0.1. There is no user authentication, database encryption or automatic backup. Use a trusted computer. Before backing up, stop the server and copy `data/ledger.sqlite3` and the `data/ledger.files` folder to protected storage. Git ignores the data directory except for its placeholder. Keep real records out of source files and tests.

## Tests

Run `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`. Tests create temporary databases separate from your books. Run `node --test` with each `tests/*.test.js` file and Node.js 20+ to check statement, date and tax calculations. GitHub runs all of them on every pull request.

To check the shipment list, return credit and invoice forms at desktop, tablet and phone widths, install Google Chrome and run `python -m pip install playwright==1.62.0` in your test environment. From the repository root, run `python -m tests.browser_shipping`. This uses temporary books and synthetic shipment files. The screenshots go in `reports/`. Chrome and Playwright are only needed for this browser check.

## Central Storage Backup on Windows

After the server starts listening, it asks Windows Task Scheduler to run the **Central Storage Backup** task. Both the desktop and online servers request a backup after binding their port. Account administration, backup and recovery commands skip this step.

Windows setup includes an offline copy of [Central Storage Backup](https://github.com/bartytime4life/Business-Central-storage-Backup). Run **Install.cmd** to set up backups. Windows setup reuses Node.js 24+ with SQLite and Python 3.13+ with Tk and SQLite. On x64 and ARM64, setup downloads missing runtimes from Nodejs.org and Python.org, verifies their checksums and installs private copies for this account. Downloads require internet access. Existing installations and the system PATH stay unchanged. The Windows server installer also requests setup. Keep the dedicated Ledger service backups for its separate data directory. The first app installs the backup panel in a sibling folder and registers the daily 9 AM task for the signed-in account. Subsequent installs reuse it. Existing schedules and cloud settings are preserved. Open **Launch.cmd** in the backup folder to check the last archive. If setup fails, correct the reported issue and rerun Install.cmd. Set `CENTRAL_BACKUP_ON_START=0` to skip automatic setup and backup requests during testing.
