# Troubleshooting

Find the message or problem, then try the steps in order. For messages while you're keeping books, see [Messages and what to do](help/messages.md).

- [Installing on Windows](#installing-on-windows)
- [Starting Ledger](#starting-ledger)
- [Signing in](#signing-in)
- [Unfinished forms and the assistant](#unfinished-forms-and-the-assistant)
- [The other apps](#the-other-apps)
- [Updates and backups](#updates-and-backups)
- [A server](#a-server)
- [Ask for help](#ask-for-help)

## Installing on Windows

| What you see | What to do |
| --- | --- |
| **Windows protected your PC** | The files aren't signed. Choose **More info**, then **Run anyway** |
| **Missing requirements.txt. Extract the complete Accounting app.** | You opened `Install.cmd` inside the ZIP. Right-click the ZIP, choose **Extract All**, and run it from the new folder |
| A script is blocked, or **running scripts is disabled on this system** | Delete the extracted folder. Right-click the ZIP, choose **Properties**, tick **Unblock**, and extract it again. If it still happens, your organization may block scripts, so ask whoever manages the computer |
| **Could not install Ledger packages. Check internet access and retry Install.cmd.** | Check the connection. On an office network, ask whether `pypi.org` and `files.pythonhosted.org` are allowed. Then run it again |
| **Existing .venv is not a Python environment. It was left unchanged.** | Delete the `.venv` folder inside the Ledger folder. It holds only downloaded packages. Then run `Install.cmd` |
| **Another copy of Accounting is registered at** a folder | The backup already protects a Ledger somewhere else. Use that one, or [remove it](uninstall.md) first |
| **Multiple backup folders found** | Keep one `Business-Central-storage-Backup` folder beside Ledger, and move the others away |
| **Central Storage Backup is disabled** | Someone turned the daily backup off. Open **Task Scheduler** and enable **Central Storage Backup** |

Running `Install.cmd` again is safe. It never touches your books.

## Starting Ledger

| What you see | What to do |
| --- | --- |
| The window closes at once | Open the Ledger folder, type `cmd` in the address bar and press **Enter**. Type `Launch.cmd` and press **Enter**. The message now stays on screen |
| **Only one usage of each socket address**, or **address already in use** | Ledger is probably open already. Go to <http://127.0.0.1:8765/> for the single-user app or <http://127.0.0.1:8766/> for the online edition |
| The browser says it can't connect | Ledger isn't running. Start it, and keep its window open while you work |
| Your books look empty | You opened the other edition, or another copy. The two editions keep [separate books](how-it-works.md#the-two-editions). Try `Launch.cmd single` and `Launch.cmd online`, and look for a second Ledger folder |
| It refuses to start in a Dropbox, OneDrive or Google Drive folder | Move the shared folder to this computer's own disk. Syncing open books can damage them |
| It refuses to start because books are still in `data/online` | You connected the shared folder after you began. Stop Ledger, back up, move everything in `data/online` into the `ledger` folder of the shared folder, and start again |
| It says something about `site.json` | The file breaks a shared rule. Compare it with [the example](alignment/site.example.json), and check the site ID and time zone |

## Signing in

| What you see | What to do |
| --- | --- |
| **Email or password is incorrect.** | Check the email first. If email is set up, choose **Reset it by email**. Otherwise ask whoever runs Ledger for a reset link |
| **Too many attempts. Wait 15 minutes and try again.** | Wait, or use a reset link |
| **That code is incorrect or was already used.** | Wait for the next code. Set the phone's clock to automatic, because the codes depend on the time |
| You lost your phone | Use one of your ten recovery codes. If those are gone too, whoever runs Ledger can turn two-step sign-in off for you |
| **This company requires two-step sign-in.** | Open **All companies** and turn it on for yourself |
| **Unknown address.** | You opened Ledger by a different address than the one it was set up with. Use `127.0.0.1` instead of `localhost`, or the server's full web address |
| You can't create an account | This Ledger accepts only invited people. Ask an owner for an invitation link |

If you run Ledger on this computer and nobody can sign in, make a reset link yourself. In the Ledger folder:

```powershell
.venv\Scripts\python.exe src\online.py reset-password you@example.com
```

On a server, use the commands in the [Windows](server-windows.md#add-pilot-businesses) or [Linux](server.md#add-pilot-businesses) guide.

## Unfinished forms and the assistant

| What you see | What to do |
| --- | --- |
| A form opens by itself | It's one you didn't finish. Save it, or close it to clear it. See [If you're interrupted](help/home.md#if-youre-interrupted) |
| **Central draft backup unavailable. Keeping this browser copy and retrying.** | The computer that runs Ledger can't save unfinished forms. Check that its disk isn't full, and that the account that runs Ledger can write to the `Central Storage Backups` folder in its user profile. On a server, [update Ledger](install.md#keep-it-up-to-date) first |
| **Draft storage unavailable or full. Keep this tab open and save your work.** | The browser can't keep anything. Save the form. Then leave the private window, or allow Ledger's address to store data |
| **Draft backed up locally. Retrying Google Drive.** | The form is safe on this computer. Check that Google Drive for desktop is running and signed in |
| **No local answer.** in Ask Qwen | Ledger can't reach Ollama, or the model isn't there. Start Ollama. Then run `ollama list` on the computer that runs Ledger. The list must have the model that the message names. If the model is there, the computer may not have enough free memory for it |
| **Local Qwen is disabled or the model is unsupported.** | `SUITE_QWEN_MODEL` is set to `off` or to another model. [Reference](reference.md#settings) lists the ones it can use |
| **Only a locally installed Qwen model is allowed.** | The model with that name runs in the cloud. Remove it with `ollama rm` and its name, and download it again |
| **Qwen is answering another question. Try again shortly.** | It answers one question at a time. A first answer can take a few minutes |

## The other apps

| What you see | What to do |
| --- | --- |
| **Settings** has no **Purchasing Manager** or **Shipping & Receiving** | Ledger doesn't have the shared folder. Check that it's the online edition. Then run [**Connect the apps**](suite.md#1-choose-the-folder-they-share) and open Ledger again |
| **These apps already have records.** in **Connect the apps** | Nothing was changed. Close the apps, [back up](backups.md), and move each file it lists to the place it names. Then run it again |
| **The apps already use different folders** in **Connect the apps** | They were connected by hand before. Press **Start**, type `environment variables`, open **Edit environment variables for your account**, and give every setting that ends in `_DATA_ROOT` the same folder. Then run it again |
| **This Ledger has more than one company** | Choose the company [with a command](suite.md#3-turn-on-what-they-share) |
| **Bills → Orders** or **Invoices → Shipments** is empty | Check that the order was sent, or the shipment left, in the other app. Check that both apps use the same folder |
| A warning above the list says a file was refused | A shared file is missing or was changed. Restart the app it came from. If the warning stays, restore the `outbox` folder from a backup. Your books aren't affected |
| A shipment line has no price | The sale in Production Demand Desk is missing or doesn't match. Check the original order and type the agreed price |
| A bill can't be paid because it is waiting for delivery | The goods haven't been recorded as received. Record them in Purchasing Manager, or tick **Pay before delivery** for a deposit |

## Updates and backups

| What you see | What to do |
| --- | --- |
| **No changes made because backup did not complete.** in `status.txt` | Updates wait for a good backup. Open **Central Storage Backup** and choose **Back up now**. Its message says what is wrong |
| **Previously protected projects missing** | An app was moved or deleted. Put it back, or follow [the steps for removing one](uninstall.md#remove-only-ledger-and-keep-the-other-apps) |
| An app is listed as deferred because a file was edited | The updater won't overwrite a program file you changed. Restore the original file, or keep the change and update by hand |
| Ledger didn't come back after an update | Open it again from **Start → Business Suite → Accounting** |
| **Automatic backups have stopped.** under **Settings → Backups** | The message says why. The warning goes once a backup works |
| **Backups are still being made, but without these attached files** | Remove each file from the invoice or bill it names and attach it again. The books and all other files are backed up meanwhile |
| A file's copy in the backup folder is damaged | Ledger's own backups are in `data/online/backups`, or `C:\ProgramData\Ledger\backups` on a Windows server. Delete the file the message names. Ledger saves a good copy within 15 minutes, once the file on the invoice or bill is good |
| **RECOVERY IS NOT COMPLETE** after `recover` | Everything it doesn't list is back. See [After an incomplete recovery](#after-an-incomplete-recovery) |
| The disk is filling up | Old ZIPs in `Central Storage Backups` are never deleted. Copy the ones you want to keep to another disk, then delete the oldest |

### After an incomplete recovery

`recover` brings back everything it can and lists the rest. The list is also saved as `not-recovered.txt` in the data folder. On a Windows server that is `C:\ProgramData\Ledger\data`. Tell each business what is missing from its books.

- **An attached file is missing or damaged.** Its invoice or bill is back, without the file. **Settings → Backups** keeps warning its owners until it is put right. Delete the damaged copy from the backup folder if there is one, at the location in the list. Then an owner or bookkeeper removes the file from the invoice or bill, and attaches the original again if they have it.
- **The newest backup is damaged, so the books are from an earlier day.** Enter again what came after that day.
- **No backup was found, or every backup is damaged.** Look for an older off-site copy before anyone uses that company. Its books will start empty.

If the newest list of people and companies is damaged, `recover` stops and changes nothing. Its message says how to use the one before it.

## A server

| What you see | What to do |
| --- | --- |
| The page doesn't load, or the certificate is wrong | The DNS record may not have updated yet, or port 80 or 443 is closed. Try from a phone that isn't on your Wi-Fi. Then read the web server's log: `C:\ProgramData\Ledger\web\caddy.log` on Windows, `docker compose logs caddy` on Linux |
| Email isn't sent | Run the `test-email` command in [Email](email.md). Check that the service says your domain is verified |
| **Connect** doesn't show for an accounting system | Its keys aren't on the server yet. See [Connections](connections.md) |
| **Desktop Central Storage Backup setup failed.** at the end of the Windows server setup | Ledger is installed and running. This is a [separate backup](server-windows.md#set-it-up) for business apps on a desktop, and it never holds the server's books. If the server runs only Ledger, ignore it |
| The off-site backup is missing | On Windows, read `C:\ProgramData\Ledger\logs\backup.log`. On Linux, read `ledger-backup.log` in your home folder |

## Ask for help

Ask the person who set up your Ledger first. If you are that person, [open an issue](https://github.com/bartytime4life/Accounting/issues) with:

- the page you were on, and what you did
- the exact message
- your edition, and how you installed it

**Issues are public.** Leave out names, amounts, bank files, passwords and screenshots of real books. For a security problem, [report it privately](../SECURITY.md).
