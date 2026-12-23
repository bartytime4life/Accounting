# Data root

Version 0.2.1. One folder holds every module's data for a site.

## Layout

```text
<data root>/
  site.json             site name, currency, time zone, level, Dropbox switches
  purchasing/           purchasing.sqlite
  ledger/               sign-in directory and one books file per company
  desk/                 desk.sqlite
  shipping/             shipping.sqlite
  outbox/               desk/  purchasing/  ledger/  shipping/
  intake/               inbound documents
  exports/              reports made for people outside the system
  snapshots/            purchasing/  ledger/  desk/  shipping/
  reconcile/            exception reports
  model/                log of every LLM draft
```

A module creates its own folders when it first starts. It never creates, changes or deletes another module's folder.

## Settings

Each module is told where the data root is by its own setting. All point at the same folder.

| Module | Setting | Database goes to | Backups go to |
| --- | --- | --- | --- |
| purchasing | `PURCHASING_DATA_ROOT` | `purchasing/purchasing.sqlite` | `snapshots/purchasing/` |
| ledger | `LEDGER_DATA_ROOT` | `ledger/` | `snapshots/ledger/` |
| desk | `DESK_DATA_ROOT` | `desk/desk.sqlite` | `snapshots/desk/` |
| shipping | `SHIPPING_DATA_ROOT` | `shipping/shipping.sqlite` | `snapshots/shipping/` |

- With the setting absent, a module behaves exactly as it did before this spec.
- A module's older, more specific settings (`PURCHASING_DB`, `PURCHASING_BACKUPS`, `LEDGER_DATA`, `LEDGER_BACKUPS`, `DESK_DB`, `DESK_BACKUP_DIR`, `SHIPPING_DB`, `SHIPPING_BACKUPS`) still win when set.
- The data root must be a full path, not a relative one.

## Rules a module enforces at start

1. **Not in a synced folder.** A module refuses to start when the data root is inside a Dropbox, OneDrive or Google Drive folder. A live database in a synced folder can be corrupted or forked into conflicted copies.
2. **No silent empty start.** When the data root has no database for the module, and the module's old default location does, the module refuses to start and says where the old data is. It does not move data by itself.
3. **A valid `site.json`, if there is one.** A module refuses to start on a `site.json` that breaks the rules below. A missing `site.json` is allowed in this version.

### Recognizing a synced folder

Split the path on `/` and `\`. Compare each part without regard to capitals. The path is in a synced folder when any part:

- equals `dropbox`, `google drive`, `googledrive` or `my drive`, or
- starts with `dropbox (`, `onedrive` or `googledrive-`.

This is a name check. It catches the folders the sync programs create by default. It cannot catch a synced folder that was given an unrelated name.

## site.json

Written by the person setting up the site. Modules only read it.

| Field | Rule |
| --- | --- |
| `spec` | The spec version the file was written for, for example `0.2.0` |
| `site` | Short ID: lower-case letters, digits and single hyphens, 1 to 40 characters |
| `name` | The business name, 1 to 80 characters |
| `currency` | One of `supported_now` in `conventions.json` |
| `time_zone` | `UTC`, or an IANA name such as `America/Chicago` |
| `level` | `1`, `2` or `3` |
| `suite` | `null` at level 1. `microsoft` or `google` at levels 2 and 3. At level 3 it names the home suite |
| `dropbox` | Exactly four true-or-false switches: `intake`, `exports`, `backup`, `bridge` |

Other fields are ignored. `site.example.json` is a valid file to copy. `data-root.cases.json` lists files and paths with the answer every module must give.

## Moving an existing installation into a data root

1. Ask everyone to sign out, then stop the module.
2. Make a backup the module's usual way.
3. Create the data root on the computer's own disk, outside any synced folder.
4. Move the module's database into its folder in the layout above.
5. Save the module's data root setting, then start the module.
6. Check that recent records are there before anyone resumes work.
