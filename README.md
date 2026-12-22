# Ledger

Single-user USD bookkeeping on one computer. Requires Python 3.11+ with SQLite and a modern browser. No packages to install.

## Run

From the repository root, run `python src/app.py` and open [Ledger](http://127.0.0.1:8765/). Use Ctrl+C in that terminal to stop the server.

## Record and review transactions

1. Review the 14 starter accounts. Use **Add account** for a unique name and a 3–8 digit code.
2. Choose **New entry**, confirm the date and describe the transaction.
3. Enter positive amounts with up to two decimal places. Use each account once. Choose **Add line** for splits. Debits and credits must match before the server accepts the entry.
4. Review the **Journal**. Select an account in the chart or **Trial balance** to inspect its entries. The report includes all dates, including future entries.

Posted entries cannot be edited in the app. To reverse a mistake, create a new entry referencing the original number and swap its debits and credits. Then post the corrected entry.

## Storage and limitations

The server listens only on 127.0.0.1. There is no user authentication, database encryption or automatic backup. Use a trusted computer. Before backing up, stop the server and copy `data/ledger.sqlite3` to protected storage. Git ignores the data directory except for its placeholder. Keep real records out of source files and tests.

## Tests

Run `python -m unittest discover -s tests -v`. Tests create temporary databases separate from your books.
