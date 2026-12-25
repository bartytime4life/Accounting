# Ledger and the Business Suite

Ledger is complete on its own. It is also the bookkeeper in a suite of eleven business apps. Seven of them follow an order together, so each step is entered once and the next app picks it up. [Payroll](#payroll) works out each payday. The [other three](#equipment-safety-and-training) look after equipment, safety and training.

<p><picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/suite-dark.svg">
  <img alt="Ledger at the center of the suite. Sales sends orders to Production Demand Desk. Purchasing Manager shares orders and receipts, and Shipping and Receiving shares shipments. Ledger shares customers, bills, payments and budgets. Operations checks all of it, and Workflow turns it into tasks. Payroll makes a file for each payday that you post in Ledger. Maintenance, Compliance and Safety, and Continuing Education and Training keep their own records and can send tasks to Workflow" src="images/suite-light.svg">
</picture></p>

- [What each app does](#what-each-app-does)
- [One order, from quote to payment](#one-order-from-quote-to-payment)
- [Connect them on one Windows computer](#connect-them-on-one-windows-computer), or [on a server](#connect-them-on-a-server)
- [Bills from purchase orders](#bills-from-purchase-orders) and [invoices from shipments](#invoices-from-shipments), in detail
- [What is shared, and what isn't](#what-is-shared-and-what-isnt)
- [Disconnect](#disconnect)

## What each app does

| App | What it keeps | What passes between it and Ledger |
| --- | --- | --- |
| [Sales](https://github.com/bartytime4life/Sales) | Quotes and customer orders | Reads Ledger's customers. Its orders reach Ledger through Production Demand Desk, with their price and order number |
| [Production Demand Desk](https://github.com/bartytime4life/production-demand-desk) | What to make, when, and from what | Ledger reads each sale and its price. The desk reads Ledger's customers, and any budget you share |
| [Purchasing Manager](https://github.com/bartytime4life/purchasing-manager) | Requests, orders to vendors, receipts and stock | Ledger enters bills from its orders. Purchasing shows which are billed and paid |
| [Shipping & Receiving](https://github.com/bartytime4life/bartytime4life-Shipping---Receiving) | What arrives, what leaves and what comes back | Ledger creates invoices from shipments and credits for returns. Shipping reads Ledger's customers |
| **Ledger** | Customers, invoices, bills, payments, budgets and the books | It shares customers, which bills are paid, and the budgets you choose |
| [Operations](https://github.com/bartytime4life/Operations) | Findings. It checks the other apps against each other | Checks Ledger's bills and payments against what was ordered and received, and points out shipments with no invoice |
| [Workflow](https://github.com/bartytime4life/Workflow) | Who does what next | Builds its task list from what the other apps share |

### Payroll

[Payroll](https://github.com/bartytime4life/Payroll) turns hours and salaries into pay, taxes and deductions, and a second person approves them. For each approved payroll it makes a file with one balanced journal. In Ledger, somebody [chooses that file, checks the entry and posts it](help/journal.md#post-a-payday-from-payroll). Nothing is posted by itself, and Ledger refuses to post the same payroll twice.

Ledger gets totals only. Names, pay rates and bank details stay in Payroll, which doesn't use the shared folder. Payroll is new. [Read what it doesn't do](https://github.com/bartytime4life/Payroll/blob/main/docs/limits.md) before you pay anyone from it.

### Equipment, safety and training

These three come with the suite too. They keep their own records and exchange nothing with Ledger. Each can hand a task to someone in Workflow.

| App | What it keeps |
| --- | --- |
| [Maintenance](https://github.com/bartytime4life/Maintenance) | Equipment, work orders, spare parts and what each repair cost |
| [Compliance & Safety](https://github.com/bartytime4life/compliance-safety) | Incidents, hazards, inspections and who follows them up |
| [Continuing Education & Training](https://github.com/bartytime4life/Continuing-Education-Training) | Courses, who has passed them and what is due for renewal |

A repair that cost money still needs a bill or a journal entry in Ledger.

### Employee Portal

The [Employee Portal](https://github.com/bartytime4life/Employee-portal) is a home page for your staff, with news, policies, shifts and links to the other apps. It exchanges no records with Ledger, and the suite installer doesn't include it. [Install it](https://github.com/bartytime4life/Employee-portal/blob/main/docs/install.md) on its own.

### What holds them together

[Central Storage Backup](https://github.com/bartytime4life/Business-Central-storage-Backup) saves a daily copy of all eleven apps, and the [suite installer](install.md#with-the-other-business-apps) sets everything up at once.

Each app has its own database, and none opens another's. The seven that follow an order share files through one folder instead, called the outbox. Records are added and never edited, and each batch has a checksum, so an app can tell when something is missing or was changed. [The shared rules](alignment/README.md) describe the files.

## One order, from quote to payment

<p><picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/journey-dark.svg">
  <img alt="The journey of one order. Sales quotes and books it, Production Demand Desk plans it, Purchasing Manager buys the parts, Shipping and Receiving sends it, and Ledger invoices it and records the payment" src="images/journey-light.svg">
</picture></p>

| Step | Where | What Ledger does |
| --- | --- | --- |
| 1. The customer accepts a quote | Sales | Supplies the customer's name, address and terms |
| 2. The sale is planned, with its agreed price | Production Demand Desk | Reads the price for the invoice later |
| 3. Parts are ordered | Purchasing Manager | Lists the order under **Bills → Orders** |
| 4. The parts arrive | Shipping & Receiving, then Purchasing Manager | Marks the order **To bill** |
| 5. The vendor's bill comes in | **Ledger** | Fills in the bill from what arrived. You check it, post it and pay it |
| 6. The finished goods leave | Shipping & Receiving | Lists the shipment under **Invoices → Shipments** |
| 7. The customer is invoiced | **Ledger** | Fills in the invoice from what left, at the agreed price. You check it and post it |
| 8. The customer pays | **Ledger** | Records the payment and matches it to the bank statement |
| Anything that doesn't add up | Operations | Appears as a finding, such as a bill for more than arrived |

Nothing posts to your books by itself. A person checks and posts every bill and invoice.

## Connect them on one Windows computer

The [suite installer](install.md#with-the-other-business-apps) puts the apps on the computer. Connecting them is a one-time job. Ledger's online edition is the one that connects.

> [!NOTE]
> Do this before you keep real books, if you can. Books in the single-user app can't be moved to the online edition. They stay where they are, and open with `Launch.cmd single` in the Accounting folder.

### 1. Choose the folder they share

Choose **Start → Business Suite → Connect the apps**. If it isn't there, run the [suite installer](install.md#with-the-other-business-apps) once more to add it. A window asks for three things:

| It asks for | What to type |
| --- | --- |
| A shared folder | Press **Enter** for `C:\SiteData`, or type another. It must be on this computer's own disk, and not in a folder that Dropbox, OneDrive or Google Drive syncs, because syncing open books can damage them |
| Your business name | The name your business goes by. The shared files carry a short ID made from it, such as `main-street-shop`, which can't be changed later |
| Your time zone | Press **Enter** if the suggestion is right, or type one such as `America/New_York` |

It checks everything before it changes anything. If an app already has records, it lists the files to move and stops. Close the apps, [back up](backups.md), move those files, and run it again.

Only you and this computer's administrators can open the new folder. The seven apps that share files use it from now on. Payroll, Maintenance, Compliance & Safety, and Continuing Education & Training keep their own.

### 2. Open the apps again

Close the apps and open them from **Start → Business Suite**. If Production Demand Desk was running, right-click its icon by the clock and choose **Restart desk**.

**Accounting** now opens Ledger's online edition, with its books in `C:\SiteData\ledger`. Create your account and add your company there. Create your desk in Production Demand Desk.

### 3. Turn on what they share

| In | Choose | Note |
| --- | --- | --- |
| Production Demand Desk | **Settings → Export files → Turn on** | One desk publishes for a business, and it can't be changed later |
| Production Demand Desk | **Purchasing → Use Purchasing Manager** | It then plans with Purchasing Manager's stock and orders |
| **Connect the apps**, once more | Your desk's ID, when it asks | The desk shows the ID after its name. Open Sales again, and it can send orders there |
| Ledger | **Settings → Purchasing Manager → Read orders** | An owner does this |
| Ledger | **Settings → Shipping & Receiving → Share customers and read shipments** | An owner does this. It shares every customer's name, address and terms |

If Ledger has more than one company, Settings can't choose for you. Run this from the Ledger folder instead, with the name of the company to connect:

```powershell
.venv\Scripts\python.exe src\online.py connect-purchasing "Your Company"
.venv\Scripts\python.exe src\online.py connect-shipping "Your Company"
```

### 4. Try one order

Make up a customer and take one small order through all the steps [above](#one-order-from-quote-to-payment). Then void the invoice and the bill, so they don't count.

To see it working first, [open the demo](install.md#try-the-demo). It has orders under **Bills → Orders** and shipments under **Invoices → Shipments**.

### By hand, without the suite installer

If your apps came from ZIP files or Git, this does the same as step 1. In PowerShell, in the Ledger folder:

```powershell
New-Item -ItemType Directory C:\SiteData
Copy-Item docs\alignment\site.example.json C:\SiteData\site.json
foreach ($app in "LEDGER", "PURCHASING", "SHIPPING", "DESK", "SALES", "OPERATIONS", "WORKFLOW") {
    [Environment]::SetEnvironmentVariable("${app}_DATA_ROOT", "C:\SiteData", "User")
}
notepad C:\SiteData\site.json
```

In Notepad, change `site` to a short ID in lowercase letters, digits and hyphens, change `name` and `time_zone`, and save. Everyone who uses the computer can open a new folder on `C:`, so limit who can. [Move the records](alignment/data-root.md#moving-an-existing-installation-into-a-data-root) that the apps already have. To let Sales send orders, follow [its own guide](https://github.com/bartytime4life/Sales/blob/main/docs/companions.md#connect-sales-to-demand-desk).

## Connect them on a server

On your own Windows server, one command connects Ledger to the folder. See [Connect the other apps](server-windows.md#connect-the-other-apps). To let your team open the apps from other computers in the office, follow [the Sales guide](https://github.com/bartytime4life/Sales/blob/main/docs/companions.md#private-access), which covers all of them.

The Linux setup with Docker doesn't include the shared folder yet.

## Bills from purchase orders

**Bills → Orders** lists orders sent to vendors, with what was ordered, received and billed. **To bill** means something arrived that isn't on a bill yet.

Choose **Enter bill**. The form starts with what arrived. Check it against the vendor's bill, add shipping or other charges, choose the accounts and post. Each line notes when the quantity is more than has arrived, or the price differs from the order. Those are warnings, and you decide.

- **Quantities.** Ledger refuses to bill more than was ordered. If an order was closed early, it refuses more than was received. Voiding a bill frees its lines, but a credit doesn't.
- **Vendors.** The first bill links the vendor here to the vendor there by number, so either name can change later. If the vendor is already in Ledger under another name, choose that name on the first bill.
- **Paying before delivery.** Until everything on a bill has arrived, Bills shows **Awaiting delivery**, and recording a payment needs **Pay before delivery** ticked, as for a deposit. The journal then says the payment was made before delivery. What arrived counts toward the oldest bill first, and items the vendor credited are no longer waited for. If Ledger can't read the order, it asks for the same tick. A payment already in the journal or on a bank statement is never held, because that money has moved.
- **One company.** One company in Ledger reads the orders, and everyone with access to it can see them.

Purchasing Manager then shows which of its orders are billed and paid. A change is shared as soon as it is saved. A delivery that changes a bill's status is shared within a minute.

## Invoices from shipments

**Invoices → Shipments** lists what left and how much of it is on an invoice. Choose **Create invoice**. The form starts with the units not invoiced yet. Check each price, choose the account and sales tax, and post.

**Prices** come from confirmed or fulfilled sales in Production Demand Desk. If the sale is missing, the item or stock source differs, or the sale names a different customer, Ledger flags that line and leaves its price blank. Check the original order and enter the agreed price yourself. The shipment shows an order number only when its sales agree on one.

**Quantities.** Ledger refuses to invoice more than was shipped. Voiding an invoice frees its units.

**Returns.** When Shipping & Receiving records that goods came back:

- Units not invoiced yet drop off the invoice.
- Units already invoiced show as **To credit**. **Credit return** fills in each returned quantity at the original price, up to what is left on that item. A credit entered from the invoice itself doesn't count for the shipment.
- If a shipment is on several invoices, choose the one the return belongs to. Ledger updates the remaining units after each credit. To adjust something else, such as freight, open **Credit or refund** on the invoice.
- **Check returns** means a return names a different line, item or sale, or more came back than was sent. Correct it in Shipping & Receiving and reload. Other shipments stay available.

**Nothing to invoice.** Use **No invoice needed** or **No credit needed** for samples, warranty replacements and the like, and give a reason. If both sides are open, **No invoice or credit needed** closes them together. If only one side needs it, post the other first. The shipment opens again if more comes back or the invoice is voided. A shipment with no invoice after five days shows how long ago it left.

**Cancelled.** If a shipment is cancelled after it was invoiced, the list says so, and you void the invoice.

Ledger checks the quantities again when you post. If somebody else credited the return, or the shipment changed while you had the form open, reload and check the remaining units. If a return is cancelled after you credited it, its units can be invoiced again.

## What is shared, and what isn't

Everything shared is in the `outbox` folder inside the shared folder. **Anyone who can open that folder can read it**, so give access only to people who may see it.

| Ledger shares | When | What is in it |
| --- | --- | --- |
| Customers | After you choose **Share customers and read shipments** | Name, address, payment terms and whether they're active. Each gets a permanent number such as `CUS-0001`, so a customer can be renamed at any time. Numbers are never reused, even after restoring a backup |
| Bills for Purchasing Manager's orders | After you choose **Read orders** | Amounts, and whether each is paid |
| Payments on those bills | The same | Date, amount and account code. A payment you undo is shared as void |
| A summary for Operations, in `books.json` | After either choice | Whether your unpaid bills add up to accounts payable, and by how much not. The balance of your inventory account, if you use one. For each shipment, whether it still needs an invoice. No other balances, customers or prices |
| A budget | Only the ones where you tick **Share with Production Demand Desk and the other apps** | Account, dates and amount, with a number such as `BUD-0001`. Not what was spent |

Ledger doesn't share customers' emails, phone numbers or balances, what you owe on other bills, the customer invoices themselves, bank details, or journal entries.

**If something goes wrong with the files,** the books carry on. Nothing in them depends on the shared folder. Ledger only reads the other apps' files. It refuses one that is missing, altered or out of order, shows a warning above the list, and leaves out later changes of that kind until the file is fixed. If Ledger can't write its own files, **Settings** says why.

## Disconnect

An owner opens **Settings** and chooses **Stop reading orders** or **Stop sharing**. New updates end, and the summary for Operations is taken back. The other files already shared stay in the folder, and bills and invoices you posted stay in your books. You can turn either back on later.

To take Ledger off a computer and keep the other apps, follow [Uninstall](uninstall.md#remove-only-ledger-and-keep-the-other-apps).
