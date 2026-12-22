# Connect Ledger to other accounting software

Each system requires whoever runs Ledger to register it once as an app. That gives an ID and a secret, which stay on your server. After that, every business on your server can connect its own account.

**Status:** each connection is written from the vendor's documentation and public code, and tested against sample answers in that shape. None has been tried with a real account yet. Test each one with a trial company and compare the result with that system's own trial balance before offering it to a business.

## Set up a system

1. Register an app on the site below. For the redirect or callback address, enter `https://` + your Ledger address + `/connect/callback`.
2. On the server, copy `deploy/connections.env.example` to `deploy/connections.env`, run `chmod 600 connections.env`, and fill in the ID and secret.
   On Windows, put them in `C:\ProgramData\Ledger\settings.env` instead, using the names in `connections.env.example`.
3. Run `docker compose up -d` in `deploy`, or on Windows `Stop-ScheduledTask Ledger; Start-ScheduledTask Ledger`. The system then shows **Connect** under **Chart of accounts → Import**. Systems without keys show **Use files**.

| System | Register at | Know before you start |
| --- | --- | --- |
| QuickBooks Online | [developer.intuit.com](https://developer.intuit.com) | Accounting scope. Development keys work only with sandbox companies, so set `LEDGER_QUICKBOOKS_SANDBOX=1` with those. Live companies need production keys |
| Xero | [developer.xero.com](https://developer.xero.com) | Web app. New apps start on a [free plan](https://developer.xero.com/faq/pricing-and-policy-updates) limited to 5 connected organizations. Ledger disconnects after reading, which should free the place |
| FreshBooks | [freshbooks.com/api](https://www.freshbooks.com/api/authentication) | Add the read scopes for profile, reports, clients, invoices, bills and bill vendors |
| Wave | [developer.waveapps.com](https://developer.waveapps.com) | The business needs a [Pro or Wave Advisor plan](https://developer.waveapps.com/hc/en-us/articles/50682277703188-3-Authentication). Wave doesn't share unpaid bills |
| Zoho Books | [api-console.zoho.com](https://api-console.zoho.com) | Server-based app. Turn on multi-DC for customers outside the US |
| Sage Accounting | [developer.sage.com](https://developer.sage.com/accounting) | Read-only access |
| NetSuite | Setup → Integration → Manage Integrations, in NetSuite | Turn on authorization code grant and REST web services. An integration made this way belongs to one NetSuite account |
| Business Central | [entra.microsoft.com](https://entra.microsoft.com) | Multitenant web app with the delegated permission Dynamics 365 Business Central → Financials.ReadWrite.All. Ledger found no narrower read-only permission, but only sends read requests |
| Odoo | Nothing to register | The user pastes an API key. Works with `odoo.com` addresses, Odoo 19 or later, and only on [Custom plans](https://www.odoo.com/documentation/19.0/developer/reference/external_api.html). Delete the key in Odoo afterwards |
| QuickBooks Desktop | Not available | Files only |

## What Ledger does with the access

- The person approves access on the other system's own site. Ledger never sees that password.
- The access key stays in memory for at most ten minutes. Ledger reads once, then discards the key and asks the system to cancel it where that is supported. If someone approves access but doesn't finish, Ledger can hold the key for one more minute, only to cancel it.
- The company's change history records who read which system.
- An owner or bookkeeper can connect. An accountant can't.

## Limits

- One company at a time, as of today, in US dollars. For an earlier day, use files.
- Ledger assumes a calendar year when separating this year's income from earlier years for FreshBooks, NetSuite and Odoo.
- Up to 1,000 accounts, 5,000 new contacts and 1,000 unpaid documents.
- Past transactions, products, attachments and payroll don't come across.
