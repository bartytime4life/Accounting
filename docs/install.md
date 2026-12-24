# Install Ledger

Ledger runs on your own computer or server, so there is no account to open with a company first. Pick the way that fits.

<p><picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/install-dark.svg">
  <img alt="Which way to install: the demo to look around, the ZIP for one Windows computer, the suite installer for all the business apps, the manual steps for a Mac or Linux computer, or a server for people in different places" src="images/install-light.svg">
</picture></p>

| You want to | Use | You need |
| --- | --- | --- |
| Look around with made-up books | [The demo](#try-the-demo) | A Windows, Mac or Linux computer |
| Keep books on one Windows computer | [The ZIP download](#on-a-windows-computer) | Windows 10 or later, 64-bit |
| Run Ledger with the other business apps | [The suite installer](#with-the-other-business-apps) | Windows 10 or later, 64-bit |
| Keep books on a Mac or Linux computer | [The manual steps](#on-a-mac-or-linux-computer) | Python 3.11 or later |
| Share books with people elsewhere | A server: [Windows](server-windows.md) or [Linux](server.md) | A computer that stays on, and a web address |

Every way needs the internet once, to download free parts such as Python. After that, Ledger works without it.

## Try the demo

The demo opens Ledger on two years of made-up books for a furniture maker, Fernhill Joinery. It has customers, bills, budgets, jobs, bank statements, and orders and shipments from the other apps. Change anything you like. It never opens your own books.

- **Windows:** download and extract Ledger as described below, then double-click `Demo.cmd`.
- **Mac or Linux:** follow [the manual steps](#on-a-mac-or-linux-computer), then run `.venv/bin/python tools/demo.py`.

It opens in your browser, signed in as the owner. To stop it and delete everything in it, press **Ctrl+C** in its window. If you close the window instead, the next demo deletes what was left.

To see what an accountant sees, sign out and sign in as `cpa@example.com` with the password `correct horse battery`. The bookkeeper is `books@example.com`, with the same password.

## On a Windows computer

### 1. Download it

1. [Download the ZIP](https://github.com/bartytime4life/Accounting/archive/refs/heads/main.zip).
2. Right-click the ZIP and choose **Properties**. If there is an **Unblock** box at the bottom, tick it and choose **OK**.
3. Right-click it again, choose **Extract All**, and pick a folder you'll keep, such as `Documents`. Don't use a folder that Dropbox, OneDrive or Google Drive syncs, because syncing open books can damage them.

### 2. Install it

Open the extracted folder and double-click `Install.cmd`. If Windows asks whether to run it, choose **Run**, or **More info** and then **Run anyway**. Windows asks because the files aren't signed.

It doesn't need an administrator password. It sets up:

| What | Where |
| --- | --- |
| Ledger's own Python packages | `.venv`, inside the Ledger folder |
| Python and Node.js, if this computer doesn't have a recent enough copy | Private copies in your user profile. Their checksums are verified, and other programs aren't affected |
| Central Storage Backup, which saves a copy of your books every day at 9 AM and each time Ledger starts | `Business-Central-storage-Backup`, beside the Ledger folder |

### 3. Open it

Choose an edition. You can't move books from the single-user app to the online edition by copying them, so pick the online edition if you may ever want sign-in, a second person or the other apps.

| | Single-user app | Online edition |
| --- | --- | --- |
| Good for | One person who wants the simplest start | More than one person or company, or the other apps |
| Start it | Double-click `Launch.cmd` | Run `Launch.cmd online` |
| Address | <http://127.0.0.1:8765/> | <http://127.0.0.1:8766/>, which opens by itself |
| Sign-in | None. Anyone who can use the computer can open the books | Email and password, with two-step sign-in if you like |

To run `Launch.cmd online`, open the Ledger folder, type `cmd` in the address bar at the top and press **Enter**. Then type `Launch.cmd online` and press **Enter**.

Keep the black window open while you work. To stop Ledger, press **Ctrl+C** in it or close it. Bookmark the address to get back to the page.

Now follow [Getting started](help/getting-started.md).

## With the other business apps

Ledger is one of eleven business apps that one installer sets up, with a shared backup. Seven of them follow an order, from the first quote to the paid invoice. Payroll works out each payday. The other three look after equipment, safety and training.

1. [Download BusinessSuiteSetup.ps1](https://github.com/bartytime4life/Business-Central-storage-Backup/releases/latest/download/BusinessSuiteSetup.ps1) and stay online. Then right-click it and choose **Run with PowerShell**. It's a short script that you can read first. It isn't signed, so Windows may ask before running it. The [release page](https://github.com/bartytime4life/Business-Central-storage-Backup/releases/latest) lists the checksum.
2. Open **Start → Business Suite → Accounting**. That is Ledger.
3. To let orders and shipments reach Ledger, choose **Start → Business Suite → Connect the apps** before you enter any books, because books in the single-user app can't be moved later. It asks [three questions](suite.md#connect-them-on-one-windows-computer).

The apps go in `%LOCALAPPDATA%\Programs\Business Suite`. They back up every day at 9 AM and each time one starts, and they [update themselves](#keep-it-up-to-date). If you installed the suite before Payroll, Maintenance, Compliance & Safety, and Continuing Education & Training joined it, run the installer once more to add them, after the backup app has updated itself. It leaves the apps you have alone.

## On a Mac or Linux computer

You need [Python](https://www.python.org/downloads/) 3.11 or later. In a terminal:

```sh
git clone https://github.com/bartytime4life/Accounting.git ledger
cd ledger
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Then start one of the two editions:

```sh
.venv/bin/python src/app.py             # single-user app, http://127.0.0.1:8765/
.venv/bin/python src/online.py --open   # online edition, http://127.0.0.1:8766/
```

Press **Ctrl+C** to stop it. Backups are up to you here, so read [Backups](backups.md).

On Windows, the same steps work in PowerShell with `python` and `.\.venv\Scripts\python.exe`.

## On a server

A server lets people sign in from anywhere, over an encrypted connection, at your own web address.

- [Windows server guide](server-windows.md): one command sets up Ledger, HTTPS and nightly backups. It works on Windows 10, 11 and Server 2019 or later, and doesn't need Docker.
- [Linux server guide](server.md): Docker Compose runs the same three parts.

Both guides cover updates, off-site backups and recovering after losing the server. [Status](status.md) says which parts have been tested where.

Then add what you need:

- [Email](email.md) sends invoices, statements, invitations and password resets for you.
- [Connections](connections.md) reads QuickBooks Online, Xero and others once, when a business moves in.

## Add the assistant

This is optional, and the rest of Ledger works the same without it. [Ask Qwen](help/ask-qwen.md) explains bookkeeping and answers questions about text you select. It needs [Ollama](https://ollama.com/download), a free program that runs AI models on your own computer, and one of two models:

| Model | Download | Memory it uses |
| --- | --- | --- |
| `qwen2.5-coder` | About 5 GB | About 6 GB. Start with this one if you aren't sure |
| `qwen4` | About 36 GB | More than 20 GB, best on a large graphics card |

1. Install Ollama on the computer that runs Ledger.
2. Download the model. In PowerShell or a terminal:

   ```sh
   ollama pull qwen2.5-coder
   ```

3. Tell Ledger that you chose the smaller model. Skip this for `qwen4`, which Ledger looks for by itself.

   | Where Ledger runs | What to do |
   | --- | --- |
   | A Windows computer | In PowerShell, run `setx SUITE_QWEN_MODEL qwen2.5-coder:latest` |
   | A Mac or Linux computer | Put `SUITE_QWEN_MODEL=qwen2.5-coder:latest` in front of the command that starts Ledger |
   | A Windows server | Add the line `SUITE_QWEN_MODEL=qwen2.5-coder:latest` to `C:\ProgramData\Ledger\settings.env` |

4. Close Ledger and start it again. Choose **Ask Qwen** on any page and ask something short. The first answer can take a few minutes.

On a Windows server, Ollama has to run while nobody is signed in. [Its Windows guide](https://docs.ollama.com/windows) says how to run it as a service. The [Linux server setup](server.md) can't use the assistant yet, because Ledger runs in a container there and can't reach Ollama.

To turn the answers off, set `SUITE_QWEN_MODEL` to `off` in the same way. The button stays on the page.

## Keep it up to date

Back up first. Books upgrade themselves the first time a newer Ledger opens them, and an older Ledger may not open them again.

**From the ZIP.** Nothing updates by itself.

1. Stop Ledger, and copy its `data` folder somewhere safe.
2. Download, unblock and extract the new ZIP.
3. Copy everything in the new folder into your old Ledger folder, and choose **Replace the files in the destination**. Your books are in `data`, which the download leaves empty, so they stay as they are.
4. Start Ledger as usual. It checks its packages first.

**From the suite installer.** Updates arrive by themselves, when you sign in to Windows and every 15 minutes after that. A backup must succeed first. An open Ledger restarts itself once your work is safe, and the forms you were filling in come back. If Ledger doesn't, open it again from **Start → Business Suite**. The result of the last check is in `Updates\status.txt`, inside the `Business Suite` folder.

**On a server.** Follow "Update Ledger" in the guide for [Windows](server-windows.md#update-ledger) or [Linux](server.md#update-ledger).

## Move to another computer

1. Finish any forms you have open, because unfinished ones stay behind. Then stop Ledger on the old computer.
2. Install Ledger on the new one, but don't open it yet.
3. Copy the `data` folder from the old Ledger folder over the new one. It holds the books, attached files, sign-ins and backups. If the apps share a folder such as `C:\SiteData`, copy that folder instead, to the same place.
4. Open Ledger, and check that the trial balance matches the old computer.
5. [Remove Ledger](uninstall.md) from the old computer, so that nobody adds to the old books by mistake.

Something not working? See [Troubleshooting](troubleshooting.md).
