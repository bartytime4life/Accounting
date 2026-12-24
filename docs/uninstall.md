# Uninstall Ledger

Ledger has no uninstaller, and it isn't listed under **Installed apps** in Windows. Removing it means deleting its folder. **Your books are inside that folder**, so save them first.

- [Save your books first](#save-your-books-first)
- [Ledger on its own](#remove-ledger-on-its-own), from the ZIP or by hand
- [Ledger only, and keep the other apps](#remove-only-ledger-and-keep-the-other-apps)
- [The whole Business Suite](#remove-the-whole-business-suite)
- [A server](#remove-ledger-from-a-server)
- [Just start over](#start-over-with-empty-books), without removing anything

## Save your books first

1. Open Ledger. On **Chart of accounts**, choose **Export**. The ZIP holds every entry, invoice, bill, payment, contact and attached receipt as spreadsheets that open without Ledger. In the online edition, do this for each company.
2. Stop Ledger. Press **Ctrl+C** in its window, or close it.
3. Copy the `data` folder from the Ledger folder to another disk. If the apps share a folder such as `C:\SiteData`, copy that too. With this copy you can put Ledger back later and carry on where you stopped.
4. Open the copy and check that the files are there.

> [!IMPORTANT]
> You usually have to keep business records after you stop using the software. In the US, the IRS says at least [three years in most cases, and four for employment taxes](https://www.irs.gov/businesses/small-businesses-self-employed/how-long-should-i-keep-records). Ask your accountant what applies to you.

## What goes and what stays

Deleting Ledger's folder is not the same as deleting its records. This is what each part leaves behind.

| What | Where | Gone when you delete the Ledger folder? |
| --- | --- | --- |
| The program and its Python packages | The Ledger folder | Yes |
| **Books, attached files, sign-ins and Ledger's own backups** | `data`, inside the Ledger folder | **Yes** |
| The same, when the apps share a folder | `ledger` and `snapshots\ledger` in the shared folder | No |
| What Ledger shared with the other apps | `outbox\ledger` in the shared folder | No |
| Daily backup ZIPs, which include the books | `Central Storage Backups` in your user profile, and any cloud folder you chose | No. They are never deleted automatically and aren't encrypted |
| Unfinished forms | `Central Storage Backups\Drafts` in your user profile, and your browser | No |
| Settings you made | Windows user variables such as `LEDGER_DATA_ROOT` | No |
| Ollama and its models, if you [added the assistant](install.md#add-the-assistant) | Outside Ledger. On Windows and a Mac, the models are in `.ollama` in your user profile | No |

## Remove Ledger on its own

For a copy from the ZIP or from Git, on a computer with none of the other business apps.

1. [Save your books](#save-your-books-first), and stop Ledger.
2. On Windows, remove the daily backup, unless you want to keep it. In PowerShell:

   ```powershell
   Unregister-ScheduledTask -TaskName "Central Storage Backup"
   ```

   It asks you to confirm. Then delete the `Business-Central-storage-Backup` folder beside the Ledger folder.
3. Delete the Ledger folder.
4. Delete what is left, if you're sure you don't need it:
   - `Central Storage Backups`, in your user profile, or your home folder on a Mac or Linux computer. On Windows it holds copies of your books. Everywhere it holds forms you didn't finish.
   - The private copies of Node.js and Python, if setup made them: `%LOCALAPPDATA%\CentralStorage` and `%LOCALAPPDATA%\Business Central Storage Backup`.
   - Ollama, if you added it only for Ledger. Remove it like any other program, and delete the `.ollama` folder. The models in it can take many gigabytes.
   - What your browser kept. Clear the site data for `127.0.0.1` in its privacy settings.

## Remove only Ledger and keep the other apps

The other apps keep working without Ledger. The shared backup needs to know that Ledger left on purpose, though. Otherwise it reports a missing app and fails, and **updates stop for all the apps**, because each update needs a backup first.

1. [Save your books](#save-your-books-first), and stop Ledger. In an online edition that is connected, an owner first opens **Settings** and chooses **Stop reading orders** and **Stop sharing**.
2. Delete the `Accounting` folder in `%LOCALAPPDATA%\Programs\Business Suite`, and the **Accounting** shortcut in the **Business Suite** Start menu folder.
3. Open `Central Storage Backups` in your user profile. Move `status.json` to another folder, so the next backup starts a new list of what to protect. If there is an `apps.json` with a line for `"Accounting"`, remove that line.
4. Open the backup app from **Start → Business Suite**, choose **Back up now**, and check that it succeeds.

What changes in the other apps:

| App | Without Ledger |
| --- | --- |
| Purchasing Manager | Orders no longer show as billed or paid |
| Shipping & Receiving, Sales and Production Demand Desk | Customers stay as they were last shared. New ones no longer arrive from Ledger |
| Operations | Its checks on bills and payments use the last files Ledger shared |
| Payroll | Its journal files have nowhere to go. It can make them for QuickBooks Online or Xero instead |
| Maintenance, Compliance & Safety, and Continuing Education & Training | Nothing |

Leave `outbox\ledger` in the shared folder. The other apps have read those files, and removing them looks like damage. Don't run the suite installer again unless you want Ledger back.

## Remove the whole Business Suite

1. [Save your books](#save-your-books-first). Save the other apps' data too. Each app's own guide says where it is.
2. Close every app. In the `Production-demand-desk` folder, double-click `uninstall.cmd`. It stops that app, and removes its icon by the clock, its shortcuts and its startup entry.
3. Remove the scheduled tasks for backups and updates. In PowerShell:

   ```powershell
   Get-ScheduledTask -TaskName "Central Storage Backup", "Business Suite*" |
       Unregister-ScheduledTask
   ```

   It asks you to confirm each one. Don't open an app after this, because it would set up the daily backup again.
4. Delete the programs and their shortcuts:

   | Delete | Where |
   | --- | --- |
   | `Business Suite` | `%LOCALAPPDATA%\Programs` |
   | `Business Suite` Start menu folder | `%APPDATA%\Microsoft\Windows\Start Menu\Programs` |
   | `CentralStorage`, `Business Central Storage Backup` and `ProductionDemandDesk`. Look in the last one's `Exports` folder first | `%LOCALAPPDATA%` |

   Paste a path into the address bar of any folder window to open it.
5. Remove the settings you made. Press **Start**, type `environment variables`, open **Edit environment variables for your account**, and delete the ones that start with `SALES_`, `DESK_`, `PURCHASING_`, `SHIPPING_`, `LEDGER_`, `OPERATIONS_`, `WORKFLOW_`, `WF_`, `CMMS_`, `SAFETY_`, `TRAINING_`, `PAYROLL_`, `CENTRAL_` or `SUITE_`.

That leaves only your data. Keep it for as long as you need your records, then delete it:

| Data | Where |
| --- | --- |
| Everything the apps share, with Ledger's books | The shared folder, such as `C:\SiteData` |
| Sales and Workflow | `.sales`, or an older folder whose name ends in `-sales`, and `.workflow`, in your user profile |
| Maintenance | `.maintenance-desk`, in your user profile |
| Payroll, Compliance & Safety, and Continuing Education & Training | `Business Suite Data`, in your user profile |
| Backups and unfinished forms | `Central Storage Backups`, in your user profile |
| Cloud copies, if you turned them on | `Central Storage Backups` and `Business Suite Drafts`, in your Dropbox, Google Drive or OneDrive |

## Remove Ledger from a server

- **Windows server:** follow [Remove Ledger](server-windows.md#remove-ledger). It keeps the books in `C:\ProgramData\Ledger` until you delete that folder yourself.
- **Linux server:** follow [Remove Ledger](server.md#remove-ledger). It keeps the books in Docker volumes until you delete those.

Unfinished forms are kept with the books on a server, and go when you delete them.

Tell the businesses that use the server first, and give them time to export. Afterwards, remove the DNS record and any router ports you opened, and delete the off-site bucket when nobody needs those backups.

## Start over with empty books

You don't have to uninstall to clear out practice records.

- **Online edition:** add another company under **All companies**. The practice one can stay.
- **Single-user app:** stop Ledger, rename the `data` folder to something like `data-old`, and start it again. Ledger makes a new, empty one.

If your practice only added opening balances, **Undo opening balances** on **Chart of accounts** takes them back.
