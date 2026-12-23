# Backups

## Online edition

Ledger backs up a company's books on each day they change. It opens every copy and checks that it balances before keeping it.

Owners manage them under **Settings → Backups**:

| Button | What it does |
| --- | --- |
| **Back up now** | Makes a copy straight away, such as before a big import |
| **Download** | Saves a copy to your computer. It holds the books without attached files |
| **Restore** | Returns the books to that copy. Ledger saves the current books first, so you can go back |

Ledger keeps the last 35 daily copies and one from each of the last 12 months.

Backups on the same computer don't help if that computer is lost or stolen. Whoever runs your Ledger should also keep copies somewhere else.

## Single-user app

The single-user app doesn't back itself up. On Windows, `Install.cmd` sets up a separate daily backup of the whole `data` folder. Without it, stop Ledger and copy that folder to a safe place.

## Backup or export?

| | Backup | Export |
| --- | --- | --- |
| Where | **Settings → Backups** | **Chart of accounts → Export** |
| Good for | Going back to an earlier day | Your accountant, or moving to other software |
| Can be restored into Ledger | Yes | No |
| Includes attached receipts | Kept beside the backups, not in the download | Yes |
