# Getting started

This guide takes you from your first sign-in to your first closed month. Follow it in order, and stop after any section.

It is written for the online edition, where you sign in. The single-user app has no sign-in and starts with its own accounts, so skip to [Bring in your starting balances](#bring-in-your-starting-balances).

## What to have ready

Choose a start date first. The first day of a month is easiest, because your books then line up with your bank statements.

- Your Ledger web address or invitation link, from the person who set you up
- A phone with an authenticator app, such as Google Authenticator or Microsoft Authenticator
- Your bank and credit card statements for the month before your start date
- A trial balance from your old software for the day before your start date, if you have one
- A list of invoices and bills still unpaid on that day

A brand new business needs only the first two.

## Your first day

### Create your account and books

1. Open the web address or link and choose **Create an account**. The password needs at least 12 characters.
2. Under **Turn on two-step sign-in**, enter your password and choose **Set up**. Scan the code with your authenticator app, then save the recovery codes somewhere other than your phone.
3. Under **Add a company**, enter the name, the type of business and what it provides. Choose **Create books**. Ledger sets up a list of accounts to match.

If someone invited you to a company that is already in Ledger, choose **Join company** instead of adding one.

### Bring in your starting balances

![Home in brand new books, with five first steps: bring in balances from other software, enter opening balances, import a statement, make an invoice and enter a bill](../images/app/start.webp)

Ledger asks whether the business already has records somewhere else. Pick the answer that fits:

| Your situation | Choose |
| --- | --- |
| Brand new business | **Start from zero** |
| Leaving other accounting software | **Import from other software**, then **Choose files** |
| Records on paper or in a spreadsheet | **Enter opening balances** |

You can come back to this from **Chart of accounts**. [Moving in](moving-in.md) has the details. For opening balances:

1. Set the date to the day before your start date.
2. Copy each balance into Debit or Credit. Leave zeros blank.
3. Add each unpaid invoice and bill on its own line, so you can record its payment later.
4. Check that the bottom line says **Balanced**, then choose **Post opening balances**. If it shows a difference, look for a missing balance before putting it in an equity account.

> [!TIP]
> If checks you wrote or deposits you made hadn't reached the bank by that day, ask your accountant to help with step 2. Each one needs its own entry, or your first bank statement won't match.

### Add your details

1. On **Invoices**, choose **Business details**. Add your address, email and how customers should pay you. These print on every invoice.
2. If you charge sales tax, open **Sales tax** and add the combined rate you must charge. Ledger doesn't look up rates, so confirm yours with your state or local tax agency.
3. To give your accountant access, open **Settings**, enter a name or email, choose **Accountant (read-only)** and create the invitation. The link works once and expires after 7 days.

## During the month

Record invoices and bills as they happen. Everything else can wait for the bank statement. **Home** shows what is overdue, what is due in the next week and what needs doing.

| When this happens | Do this |
| --- | --- |
| You finish work for a customer | **Invoices → New invoice**. After posting, open it and choose **↓ PDF** to send it |
| A customer pays an invoice | **Receive** beside the invoice. Choose the account the money went into |
| A bill arrives that you'll pay later | **Bills → New bill**. Open it to attach a photo or PDF of the bill |
| You pay that bill | **Record payment** beside the bill |
| You buy something with a credit or debit card | Nothing yet. Sort it when the statement comes |
| You send the same invoice, or get the same bill, every month | Open it and choose **Repeat**. Ledger reminds you, and you check it before it posts |
| A customer asks for a price first | **Invoices → Estimates → New estimate**. Choose **Make invoice** when they accept |

Recording a payment doesn't move any money. It notes a payment made through your bank, by check or in cash.

## Your first month-end

Start when your bank statement for the month is ready.

### 1. Check your books against the bank

1. Download the month's transactions from your bank's website as CSV, QFX, QBO or OFX. Don't edit the file.
2. Open **Reconcile** and choose the account. Enter the dates and the opening and ending balances from the statement, then choose the file and **Preview statement**.
3. If the preview looks right, choose **Import statement**.
4. On each account's first statement, find your opening balances under **Opening items** and choose **Mark as opening**. New businesses that started from zero can skip this.
5. Choose **Match** beside each transaction you already recorded, such as an invoice payment.
6. Choose **Sort** for the rest. Pick what each one was for, then record them together. For money you took out for yourself, choose the owner's draws or distributions account. For a transfer or card payment, choose the other account.
7. When **Difference** shows $0.00 and nothing is unmatched, choose **Finish reconciliation**.

Do the same for each savings account and credit card. For a card, enter what you owe as a positive amount. If you already sorted a card payment on the bank statement, match it on the card statement instead of recording it twice.

Items left under **Outstanding ledger items** should be ones the bank hasn't processed yet, such as a check that hasn't been cashed. Anything else is probably a duplicate or a mistake.

### 2. Look over the results

- **Invoices → Who owes you**: follow up on anything late.
- **Bills → Who you owe**: check that nothing is missing.
- **Income statement**, with **Period** set to **Last month**: look for amounts that seem too high, too low or missing.
- **Balance sheet**, with **Period** set to **Last month end**: cash and card balances should make sense against your statements.
- **Sales tax**, if you charge it: see what you owe. Once you've paid the agency, choose **Record tax payment**.

### 3. Close the month

Have your accountant look first if you use one. Then open **Journal**, choose **Close books** and pick the last day of the month. Ledger then refuses changes dated on or before that day, so finished reports stay the same. Only an owner can close or reopen the books.

## If something goes wrong

Posted entries can't be edited or deleted. You cancel the wrong one and enter it again, and both stay on record. [Fixing mistakes](fixing-mistakes.md) covers every case.

If you get stuck, contact the person who set you up with Ledger. Tell them the page you were on and the message you saw.
