# Status

What has been tested, how, and what still needs a try in real life. If you're deciding whether to rely on Ledger, start here.

**In short:** the bookkeeping is complete and tested on every change. The setup for Windows has been run on real Windows machines. What needs the outside world, such as your bank's own files, a real email service and a public web address, has only been tested against stand-ins.

## Tested on every change

GitHub runs these on every pull request, so a problem shows before the change is merged.

| What | How |
| --- | --- |
| Posting, payments, credits, voids, reversals, closing, opening balances, reports, sales tax, jobs, budgets, 1099 totals | More than 300 automatic tests on Python 3.11 and 3.13, with made-up books |
| Sign-in, roles, two-step codes, invitations, change history, backups and restore, and recovering a server, with damaged or missing files too | The same, through Ledger's own web addresses |
| Dates, totals, tax and charts in the browser | More than 80 tests in Node.js |
| The help, these guides and the demo: every link, picture and button name | The same automatic tests |
| Shipments, invoices, bills, credits and a payday from Payroll on six screen sizes, from a phone to a desktop | A real Chrome browser |
| Installing from the downloaded ZIP, opening both editions, and restarting in a folder with a space in its name | A real Windows machine at GitHub |
| The Windows server: install, restart after a crash, update, nightly backup, recovery from it, and joining the shared folder | A real Windows machine at GitHub |
| What the optional assistant is given, and that it refuses a model in the cloud | The automatic tests, with a stand-in for the model |

One made-up order has also been taken through the seven business apps that follow an order, from Sales to the paid invoice, on December 23, 2026. Forms that come back after an interruption were tried in Chrome the next day, in both editions and with two people.

## Not tried in real life yet

| What | What we know | Before you rely on it |
| --- | --- | --- |
| Files from real banks and card companies | They follow the published formats and common layouts, tested with made-up files | Import one statement and check it against the paper one |
| Reading QuickBooks Online, Xero and the other systems directly | Tested against sample answers, never a real account | Use files instead, or compare the result with the old system's trial balance |
| Sending email | Tested against a stand-in service | Use the `test-email` command, then send yourself an invoice |
| A public web address and its certificate | The server runs, but not yet at a real address | Follow the guide and open it from a phone |
| Restarting the whole server computer | Restarting the program was tested | Restart the computer once and check that Ledger comes back |
| Off-site backups to a cloud provider | Tested with storage on the same machine | Practice the recovery steps |
| The suite's Windows installer, **Connect the apps**, daily backup, updates, restarts and drafts | Tested by its own checks, not by us on a real PC | Check the date of the last backup after a day |
| Answers from [Ask Qwen](help/ask-qwen.md) | A real `qwen4` answered a made-up question in the single-user app. Nobody has judged how good its answers are, and `qwen2.5-coder` hasn't been tried with Ledger | Compare each answer with the record |
| A payday from [Payroll](suite.md#payroll) | Tested with a file that Payroll itself made, for a made-up employee | Compare the first entry with the payroll |
| Scanning the two-step code, and receipt photos, with a real phone | Tested in a browser | Keep the recovery codes safe |
| A Mac | Nothing in Ledger is made for one system, but nobody has tried it there | Expect small surprises, and tell us |

## Known limits

- US dollars only.
- No pay calculations, stock quantities, time tracking or tax filing.
- Files aren't encrypted. Use disk encryption.
- Books can't be moved from the single-user app to the online edition.
- The email address someone signs up with isn't checked.
- The Linux server setup doesn't connect to the other business apps or the assistant yet.
- No outside security review has been done.

Payroll, stock and more currencies may come later. Nothing is promised.

[What has changed](../CHANGELOG.md) lists what was added and when. Found something that doesn't work? [Tell us](troubleshooting.md#ask-for-help).
