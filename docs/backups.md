# Backups

Losing the computer shouldn't mean losing the books. This page says what copies itself, what doesn't, and how to get the books back.

<p><picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/backups-dark.svg">
  <img alt="Three places for copies. On the same computer, Ledger's own daily backup undoes a mistake. In your user profile, Central Storage Backup makes a daily ZIP of every app. Somewhere else, a cloud folder or off-site storage survives a lost or stolen computer" src="images/backups-light.svg">
</picture></p>

| How you run Ledger | What copies itself | What you add |
| --- | --- | --- |
| Online edition, anywhere | Ledger's own backup, on each day the books change | A copy in another place |
| On a Windows computer, set up with `Install.cmd` or the suite installer | Also a ZIP of the whole Ledger folder, or of all the apps, at 9 AM and at each start | A cloud folder, or a disk you unplug |
| Single-user app on a Mac or Linux computer, or without `Install.cmd` | **Nothing** | [Copy it yourself](#the-single-user-app-by-hand) |
| On a server | Ledger's own backup, and a nightly encrypted copy once you set it up | [Off-site storage](#on-a-server) |

> [!IMPORTANT]
> A copy on the same disk doesn't survive a stolen laptop or a failed disk. Keep one somewhere else, and try a restore before you need it.

## Ledger's own backups

The online edition checks every 15 minutes for books that have changed since yesterday's copy, and makes a new one. Before keeping it, Ledger opens the copy and checks that nothing is damaged and that the books balance. It also checks every attached file, and warns you about one that is missing or damaged.

It keeps:

- the last 35 daily copies
- the first copy from each of the last 12 months
- the last 20 made with **Back up now**
- the last 20 saved automatically before a restore

Attached files are kept once and shared by all the copies.

**To go back to an earlier day,** an owner opens **Settings → Backups** and chooses **Restore** beside it. Ledger saves the current books first, so you can undo the restore the same way. The change history stays complete, including the restore itself. Everyone's sign-ins and roles stay as they are. An attached file that has been lost or damaged since then comes back too, if its backup copy is good.

**When a backup doesn't work,** the older ones stay, Ledger tries again every 15 minutes, and **Settings → Backups** says why.

**When an attached file is missing or damaged,** for example because antivirus software took it away, Ledger still backs up the books and every other file. **Settings → Backups** names the file and its invoice or bill until it is put right. Remove the file there and attach it again. The warning goes within 15 minutes, or when you choose **Back up now**.

**Download** saves one copy to your computer. It holds the books without their attached files. Use **Export**, on **Chart of accounts**, to get those too.

## On a Windows computer, every day

`Install.cmd` and the suite installer set up [Central Storage Backup](https://github.com/bartytime4life/Business-Central-storage-Backup), a small separate program. It makes one ZIP of every installed business app at 9 AM each day and each time an app starts, while you're signed in to Windows. It checks each ZIP by unpacking it. The ZIPs go in `Central Storage Backups`, in your user profile.

1. Open **Central Storage Backup** from the **Business Suite** Start menu folder, or `Launch.cmd` in the `Business-Central-storage-Backup` folder.
2. Check the date of the last verified copy. If it isn't recent, choose **Back up now** and read the message.
3. To keep copies in Dropbox, Google Drive or OneDrive too, choose the service, browse to a private folder it syncs, and choose **Save destinations**. This is off until you turn it on.

> [!WARNING]
> These ZIPs aren't encrypted, and old ones are never deleted. Anyone who can open the folder can read your books. Keep it private, and clear out old ZIPs yourself when the disk fills up.

It doesn't cover Ledger installed [as a Windows server](server-windows.md). That has its own nightly backup.

## The single-user app, by hand

1. Stop Ledger, so nothing changes while you copy.
2. Copy the whole `data` folder to another disk. It holds `ledger.sqlite3`, which is the books, and `ledger.files`, which is the attached files.
3. Keep several copies with their dates, not just the newest.

To restore, stop Ledger, rename the `data` folder, and put the copy in its place.

## On a server

Ledger's own daily backup runs as usual. The server guides add a copy somewhere else each night, encrypted before it leaves: [Windows](server-windows.md#set-up-off-site-backups), [Linux](server.md#set-up-off-site-backups). Without that step, every copy is on the server itself.

**After losing the server,** follow the recovery steps for [Windows](server-windows.md#recover-after-losing-the-server) or [Linux](server.md#recover-after-losing-the-server). They rebuild people, companies, books and attached files from the newest copies. A damaged file doesn't stop the rest. Ledger brings back everything else and [lists what is missing](troubleshooting.md#after-an-incomplete-recovery). Practice once before real businesses depend on it.

## Try a restore

A backup you haven't tried may not work when you need it. Twice a year:

- **Online edition:** choose **Download** beside the newest backup and check that the file isn't empty. Then make a practice company, add an entry, choose **Back up now**, add another entry and **Restore**.
- **Central Storage Backup:** its guide has [commands that check the newest ZIP](https://github.com/bartytime4life/Business-Central-storage-Backup#verify-and-recover-a-live-zip) and unpack it to a new folder.
- **A server:** follow the recovery steps on a spare computer.

## Backup or export?

A **backup** brings the books back into Ledger as they were. An **export** is spreadsheets, for your accountant, other software or your own records. It can't be restored into Ledger. Before you [uninstall](uninstall.md), make both.
