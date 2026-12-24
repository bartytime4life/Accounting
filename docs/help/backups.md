# Backups

## Online edition

Ledger backs up a company's books on each day they change. Before keeping a copy, it checks that the books in it balance. It also checks every attached file.

Owners manage them under **Settings → Backups**:

| Button | What it does |
| --- | --- |
| **Back up now** | Makes a copy straight away, such as before a big import |
| **Download** | Saves a copy to your computer. It holds the books without attached files |
| **Restore** | Returns the books to that copy, with their attached files. Ledger saves the current books first, so you can go back |

Ledger keeps the last 35 daily copies and one from each of the last 12 months.

If you see **Automatic backups have stopped.** here, the message goes on to say why.

If you see **Backups are still being made, but without these attached files**, the books and all other files are safe. Open each invoice or bill it names, remove the file and attach it again. Then choose **Back up now**, and the warning goes. If it says a copy in the backup folder is damaged, send the message to whoever runs your Ledger.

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
