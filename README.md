# Ledger

Single-user USD bookkeeping on one computer. Requires Python 3.11+ with SQLite and a modern browser. PDF downloads use ReportLab.

## Run

From the repository root on Windows, run the first two commands once and the last command each time you start Ledger.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe src/app.py
```

Open [Ledger](http://127.0.0.1:8765/). Use Ctrl+C in that terminal to stop the server.

## Record and review transactions

1. Review the 14 starter accounts. Use **Add account** for a unique name and a 3–8 digit code.
2. Choose **New entry**, confirm the date and describe the transaction.
3. Enter positive amounts with up to two decimal places. Use each account once. Choose **Add line** for splits. Debits and credits must match before the server accepts the entry.
4. Review the **Journal**. Select an account in the chart or **Trial balance** to inspect its entries. The chart and journal initially include all dates, including future entries.

Posted entries cannot be edited in the app. To reverse a mistake, create a new entry referencing the original number and swap its debits and credits. Then post the corrected entry.

## Reports

- **Balance sheet** includes every posting through the selected date. Equity includes the net balance of equity accounts plus cumulative revenue less expenses. Select **Cumulative earnings** to see the calculation. Owner draws reduce equity.
- **Income statement** defaults to January 1 through today. It includes revenue and expenses within the selected period, including both endpoints. Cost of goods sold is included in expenses. Parentheses indicate negative amounts.
- **Trial balance** shows debit and credit balances through the selected date. Both this report and the balance sheet default to today.
- **Journal** supports the same date ranges as the income statement. Posting an entry returns the journal to all dates.

Dates use the journal entry date. Each tab remembers its own selection until reload. Clear a date for an open boundary. **All dates** includes future postings. Select an account to inspect matching journal entries. These are unadjusted reports. Manual closing entries affect the reported period like any other posting.

## Cash flow and exports

**Cash flow** uses the direct method. Beginning cash includes entries before the start date. Each in-period cash receipt or payment is grouped by the offsetting account. Select a line to inspect the full entry. Internal transfers and entries without a net change in cash are omitted. Record separate transactions separately to preserve gross receipts and payments.

Use **Classify accounts** to check the mapping before relying on a statement. Changes apply to all dates. Checking and cash on hand default to Cash, equipment to Investing, and equity to Financing. Revenue, expenses, receivables, payables and the starter credit card default to Operating. Check credit card treatment against actual use. New assets and liabilities default to Review. Mark additional bank accounts as Cash and loans as Financing. Mixed entries with opposing noncash lines appear at their net cash amount under Needs review. Totals include those entries and remain provisional until reviewed.

Select **PDF** or **CSV** on the trial balance, balance sheet, income statement or cash flow tab. The download uses the displayed period. PDF shows negative amounts in parentheses. CSV uses signed USD decimals and a row type column. Filter to item rows before summing transaction detail and exclude reconciliation rows. Exports can contain private journal descriptions. Store them outside version control.

## Storage and limitations

The server listens only on 127.0.0.1. There is no user authentication, database encryption or automatic backup. Use a trusted computer. Before backing up, stop the server and copy `data/ledger.sqlite3` to protected storage. Git ignores the data directory except for its placeholder. Keep real records out of source files and tests.

## Tests

Run `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`. Tests create temporary databases separate from your books. Run `node --test tests/reports.test.js tests/flow.test.js` with Node.js 20+ to check statement calculations and date boundaries.
