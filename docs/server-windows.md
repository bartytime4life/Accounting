# Run Ledger on your own Windows server

These steps put Ledger online for a pilot. They work on 64-bit Windows 10, 11 and Windows Server 2019 or later. You don't need Docker. For Linux, use [the Linux guide](server.md).

## Before you start

- **A computer that stays on.** Turn off sleep under **Settings → System → Power**. Ledger starts with Windows, even if nobody signs in.
- **A domain name** you can edit, such as `ledger.yourcompany.com`.
- **Ports 80 and 443** reachable from the internet. At home or in an office, forward both on your router to this computer, and check that your internet plan allows it.
- **An encrypted disk.** Ledger does not encrypt its files. Turn on BitLocker, or Device Encryption on Windows Home.
- **Windows Update** turned on.

## Set it up

1. Add a DNS **A** record pointing your chosen name to your public IP address.
2. On the server, open Ledger's repository page, choose **Code → Download ZIP**, and extract it.
3. Right-click **Start**, open **Terminal (Admin)** or **PowerShell (Admin)**, and go to the extracted folder. Change the path to match yours.

   ```powershell
   cd "$HOME\Downloads\Accounting-main"
   ```

4. If none of the other business apps are on this computer, type `$env:CENTRAL_BACKUP_ON_START = "0"` first. Without it, setup also adds [Central Storage Backup](backups.md#on-a-windows-computer-every-day), the apps' shared daily backup. That one copies the folder you extracted, **not the server's books**, which have [their own backup](#set-up-off-site-backups).

   Then install Ledger with your own web address. This takes a few minutes.

   ```powershell
   powershell -ExecutionPolicy Bypass -File deploy\windows\setup.ps1 -Domain ledger.yourcompany.com
   ```

   Then open `https://` and your name. If the page doesn't load, look in `C:\ProgramData\Ledger\web\caddy.log`. The usual causes are DNS that hasn't updated yet or a closed port. Also try from a phone that isn't on your Wi-Fi, because some routers can't open their own public address.
5. Create your account. Open the link it prints within an hour and choose a password.

   ```powershell
   cd "C:\Program Files\Ledger"
   .\ledger add-user you@example.com "Your Name"
   ```

The program is in `C:\Program Files\Ledger`. The books, backups, logs and settings are in `C:\ProgramData\Ledger`, which only administrators can open.

## Add pilot businesses

Run the same `add-user` command for each business owner and send them their link privately. They add their own company and invite their own staff under **Settings**. Nobody else can sign up while `LEDGER_SIGNUP=invite`.

If someone forgets their password and [email](email.md) isn't set up:

```powershell
.\ledger reset-password person@example.com
```

If someone lost their phone and their recovery codes, first confirm who they are by phone or in person. Then run:

```powershell
.\ledger turn-off-two-step person@example.com
```

Turn on two-step sign-in for yourself under **All companies**, and ask each owner to require it under **Settings** before entering real records.

## Change a setting

Edit the settings file as an administrator, then restart Ledger.

```powershell
notepad C:\ProgramData\Ledger\settings.env
Stop-ScheduledTask Ledger; Start-ScheduledTask Ledger
```

To let businesses connect their old accounting software, add each system's keys to this file. [Connections](connections.md) explains how to get them. Importing from files works without it.

To let Ledger email invoices, password resets and invitations, follow [Email](email.md).

## Connect the other apps

Ledger can share a folder with Purchasing Manager, Production Demand Desk, Shipping & Receiving, Sales and Operations on this computer. [What each one shares](suite.md) has its own guide.

1. Use the folder the other apps already share, such as `C:\SiteData`. It must hold `site.json`. If there isn't one yet and the suite is on this computer, **Start → Business Suite → Connect the apps** [makes both](suite.md#1-choose-the-folder-they-share). Otherwise create the folder on this computer's own disk, outside Dropbox, OneDrive and Google Drive, and copy [the example](alignment/site.example.json) into it as `site.json`. Change the site, name and time zone.
2. From the extracted Ledger folder, run setup again with that folder. It keeps your settings, address and books.

   ```powershell
   powershell -ExecutionPolicy Bypass -File deploy\windows\setup.ps1 -SiteData C:\SiteData
   ```

3. Sign in as an owner and turn on **Settings → Purchasing Manager** and **Settings → Shipping & Receiving**. If this Ledger has more than one company, choose the one to connect here instead:

   ```powershell
   cd "C:\Program Files\Ledger"
   .\ledger connect-purchasing "Your Company"
   .\ledger connect-shipping "Your Company"
   ```

The books stay in `C:\ProgramData\Ledger`. In the shared folder, Ledger only writes to `outbox\ledger`. Setup gives it no access to the other apps' databases.

From then on, open Ledger at its web address. **Accounting** in the Start menu is another copy, with books of its own.

Ledger's web server keeps ports 80 and 443. If the other apps need web addresses of their own, their HTTPS proxy has to use a different port.

## Set up off-site backups

Ledger backs up changed books daily, but those copies are on the same computer. Do this before anyone enters real records.

1. Create a private bucket with any S3-compatible storage provider, and an access key that can use only that bucket.
2. Fill in the last four settings in `settings.env`. Make a long random `RESTIC_PASSWORD` and also save it in your password manager.
3. Prepare the storage once, then make the first copy.

   ```powershell
   cd "C:\Program Files\Ledger"
   .\ledger offsite init
   Start-ScheduledTask "Ledger backup"
   ```

From then on it runs every night at 2 AM. Check `.\ledger offsite snapshots` each week. A backup you haven't checked may not be there. If one is missing, look in `C:\ProgramData\Ledger\logs\backup.log`. The same log has a line with **Backup failed** when one company's books couldn't be copied. The others still are.

## Update Ledger

Download and extract the ZIP again, then run setup from the new folder without an address. It backs up the books first and keeps your settings.

```powershell
powershell -ExecutionPolicy Bypass -File deploy\windows\setup.ps1
```

People see an error for a minute or so while it restarts. Books upgrade themselves when first opened. If setup stops with an error, fix what it says and run it again.

## Recover after losing the server

Practice this once before the pilot.

1. Set up a new computer with steps 1 to 4 above. Don't create an account.
2. Put the **same** off-site settings in `settings.env`.
3. Bring back the books.

   ```powershell
   Disable-ScheduledTask Ledger; Stop-ScheduledTask Ledger
   cd "C:\Program Files\Ledger"
   .\ledger recover-offsite
   Enable-ScheduledTask Ledger; Start-ScheduledTask Ledger
   ```

If something in the backups is damaged, it brings back everything else and ends with **RECOVERY IS NOT COMPLETE** and a list. [Troubleshooting](troubleshooting.md#after-an-incomplete-recovery) says how to put it right.

Everything since the last off-site copy is lost. To undo a mistake in one company, use **Settings → Backups** instead.

## Remove Ledger

This keeps the books in `C:\ProgramData\Ledger`. Deleting that folder deletes them for good.

```powershell
foreach ($task in "Ledger", "Ledger web", "Ledger backup") { Stop-ScheduledTask $task; Unregister-ScheduledTask $task -Confirm:$false }
Remove-NetFirewallRule -Name Ledger-*
Start-Sleep 5; Remove-Item "C:\Program Files\Ledger" -Recurse
```

If setup added Central Storage Backup and no other business app here uses it, remove that as well, with step 2 of [Remove Ledger on its own](uninstall.md#remove-ledger-on-its-own). Its folder is beside the one you extracted.

## Never do this

- Don't delete or edit files in `C:\ProgramData\Ledger\data`.
- Don't run two copies of Ledger on the same data.
- Don't forward port 8766. Ports 80 and 443 are the only way in.
