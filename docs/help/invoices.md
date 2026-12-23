# Invoices

An invoice records what a customer owes you. Posting one adds to your income and to what customers owe you, on its issue date.

## Make an invoice

![The New invoice form with a customer, dates, sales tax and two items. The total updates as you type](../images/app/new-invoice.webp)

1. On **Invoices**, choose **New invoice**.
2. Enter the customer. Pick a saved name from the list to keep it consistent. A new name is saved as a customer when you post.
3. Check the number and dates. Ledger suggests the next number, and the customer's payment terms fill in the due date.
4. Add each item with a description, account, quantity and unit price. Quantities can have two decimal places, such as 1.5 hours. A description you've used before fills in its account and last price.
5. Choose the sales tax if you charge it, and untick **Taxable** on items that aren't. Choose a job if you track them.
6. Check the total, then choose **Post invoice**.

Posted invoices can't be edited. If something is wrong, [void it](fixing-mistakes.md) and post it again.

## Open an invoice

![An open invoice. It lists the items, subtotal, tax, total, what was paid and the balance, then the payment, any files, and buttons for a PDF, a repeat, a payment or a credit](../images/app/invoice.webp)

Select an invoice's number to see everything about it: the items, what has been paid, what is still owed, its files, and the journal entries behind it. The buttons at the bottom do the rest of the jobs on this page.

## Send it

![An invoice and a customer statement as PDFs, with the business's name and address, what is owed and how to pay](../images/app/papers.webp)

Open the invoice, choose **↓ PDF**, and attach the file to an email. The PDF shows your business details, the current balance and how to pay. It also says when an invoice is paid or void.

Add your name, address and how to pay once, under **Business details**. The customer's address comes from **Contacts**.

If your Ledger has an email service set up, **Email** sends the PDF for you. Replies go to the email under **Business details**. Ledger shows when it was sent, which means the email service accepted it, not that the customer opened it.

## Record what customers pay

![The unpaid invoices, oldest due date first, with their status, what was received and the balance](../images/app/invoices.webp)

1. Choose **Receive** beside the invoice.
2. Choose the account the money went into, and the date and amount. A partial payment is fine.
3. If one payment covers several invoices, tick each one. Each takes its full balance unless you change the amount.
4. Choose **Record payment**.

Ledger posts one entry for the whole payment, so it matches the one line on your bank statement.

If the payment is already in the journal, choose it under **Payment source** instead. Ledger links it without posting again.

## See who owes you

![Each customer who owes money, with what isn't due yet and what is late, in columns](../images/app/owes.webp)

- **Who owes you** shows each customer's balance by how late it is. Select a name to see the unpaid invoices. **↓ Statement** makes a PDF of everything that customer owes.
- **A/R aging** shows the same for any past date, and compares the total with account 1100. Download it as PDF or CSV.
- The filter beside the search shows only unpaid, overdue, partly paid, paid, credited or void invoices. Unpaid and overdue ones start with the oldest due date, and the rest with the newest invoice.

## Repeat an invoice

Open an invoice and choose **Repeat**. Pick how often, the next date, when payment is due and an optional last date. The copy keeps the items, prices and sales tax rate.

When one is due, **Home** and **Invoices** say so. Choose **Review**, check the numbers and dates, and post them together. Nothing posts on its own. **Repeating** lists every schedule, where you can skip the next one or stop. To change what one covers, stop it, post a new invoice and repeat that.

## Give a credit or a refund

Open the invoice and choose **Credit or refund**. Tick the items and enter how much to take off. Ledger works out the sales tax and lowers the balance. If the credit is more than what is still unpaid, Ledger also records a refund from the cash account you choose.

Credits show on the invoice PDF, on statements and on the sales tax report, on the credit's own date. They can't be edited.

## Attach files

Open an invoice and choose files under **Attach receipts**. PDF, JPEG and PNG files up to 3 MB work, up to 20 on each invoice. Large photos are made smaller first.
