# Bank and credit card statements

Once a month, compare each bank account and credit card with its statement. It catches missing entries, duplicates and mistakes, and it is the quickest way to record everyday spending.

Open **Reconcile** and choose the account at the top.

![The Reconcile page. It compares the statement's ending balance with your books and shows what is left to match](../images/app/reconcile.webp)

## Import the statement

1. Download the month's transactions from your bank's website as CSV, QFX, QBO or OFX. Use the file as it is.
2. Enter the statement's first and last day, and its opening and ending balances. After the first statement, Ledger fills in the start and opening balance for you.
3. Choose how dates look in the file, choose the file, then **Preview statement**.
4. Check the dates, amounts and signs. Money in is positive and money out is negative. If Ledger shows a difference, check the balances you typed first.
5. Choose **Import statement**. This saves a draft and doesn't change your books.

Transactions outside the statement dates are left out, so a file that covers several months works. Files can be up to 3 MB.

If you imported the wrong file, choose **Discard draft** and start again. Entries you already recorded stay in the journal.

## Your first statement for an account

Ledger already has a starting balance for the account if you entered opening balances. Under **Opening items**, choose **Mark as opening** for each entry the bank had already processed before the statement began. They must add up to the statement's opening balance. Leave out checks and deposits that hadn't reached the bank yet.

## Match what is already recorded

Choose **Match** beside each bank transaction that is already in Ledger, such as an invoice payment. Ledger offers entries with exactly the same amount. Check the date and description when there are several.

If one bank line covers several entries, such as checks deposited together, choose **Match several** and tick them. They must add up to the bank amount.

**Undo** takes a match back.

## Sort the rest

![Five bank transactions to sort. Ledger has suggested an account for three of them](../images/app/sort.webp)

Choose **Sort** to record everything that isn't in Ledger yet.

1. Pick what each transaction was for. It can be an account, or the unpaid invoice or bill it pays.
2. Ledger suggests the account you used last time for the same business. Check each suggestion. Choosing an account fills in others from the same business.
3. Leave anything you're unsure about on **Skip for now**.
4. Choose the button at the bottom to record them all together.

For money moved between your own accounts, or a payment to your credit card, choose the other account. To split one transaction between accounts, use **Create entry** instead.

## Finish

When **Difference** shows $0.00 and nothing is unmatched, choose **Finish reconciliation**. That blocks new entries on the account through the statement's last day, so the finished month can't drift.

**Outstanding ledger items** lists what is in your books but not on the statement. It should only hold things the bank hasn't processed yet, such as a check that hasn't been cashed. They carry forward to the next statement.

To correct a finished statement, choose **Reopen statement**. Only the latest one can be reopened.

## Credit cards

Cards work the same way, with two differences.

- Enter the previous and new balance as positive amounts owed.
- Charges show as negative. Payments and refunds show as positive.

A payment to the card appears on both the bank statement and the card statement. Record it once, then match it on the other.

## What files work

| File | Notes |
| --- | --- |
| CSV | Needs a date, a description and an amount, under the names banks commonly use. The amount can be one column, or separate columns for money in and out. Files without a header also work |
| QFX, QBO, OFX | Work as they are, one account in each file |

Ledger spots repeated transactions when the file gives each one an ID. Only the transactions are stored, not the file.

> [!NOTE]
> Ledger has been tested with made-up files in the layouts banks use, not yet with a file from a real bank. If yours is refused, note the message and the name of your bank.
