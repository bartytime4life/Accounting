# Security

What Ledger does to protect your books, what it doesn't do, and what is left to you.

<p><picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/security-dark.svg">
  <img alt="Layers around the books. The outer layer is yours: disk encryption, updates and who can use the computer. Then HTTPS and your own address, then sign-in with two-step codes, then a role checked on every request, then a permanent history of each change, with the books in the center" src="images/security-light.svg">
</picture></p>

**In short**

- Your books stay on your computer or server. There is no Ledger cloud, no tracking and no advertising.
- Everyone signs in with their own account. The server checks their role on every request, not just the page.
- Every change is recorded with who, when, and the values before and after.
- Ledger **doesn't encrypt its files**. Turn on disk encryption on the computer that holds them.

This page describes the online edition. The single-user app has no sign-in, so anyone who can use the computer can open its books.

## Who can do what

| | Owner | Bookkeeper | Accountant |
| --- | --- | --- | --- |
| See the books, reports, attached files and change history | Yes | Yes | Yes |
| Download reports, or export everything | Yes | Yes | Yes |
| Record, import, match and correct | Yes | Yes | No |
| Close a month | Yes | No | No |
| Reopen a closed month | Yes | No | No |
| Invite people, change roles, require two-step sign-in | Yes | No | No |
| Back up, download a backup or restore | Yes | No | No |
| Connect the other business apps | Yes | No | No |

People see only the companies they created or were invited to. Each company's books are a separate file.

## Signing in

- **Passwords** need 12 to 200 characters. Ledger stores a salted scrypt hash, never the password.
- **Two-step sign-in** asks for a code from an authenticator app. Each person gets ten one-time recovery codes. An owner can require it for a company, which blocks that company's books until the person sets it up.
- **Guessing is slowed down.** After 10 wrong tries in 15 minutes for one person, sign-in pauses for that person.
- **Sessions** last 14 days. Changing a password or turning on two-step sign-in ends the others.
- **Invitations** work once and expire after 7 days. **Password reset** links work once and expire after an hour.
- **Sign-up can be closed**, so only invited people can make an account. The server guides do this from the start.

## Between the browser and Ledger

- Ledger listens only on its own computer, at `127.0.0.1`. To reach it from elsewhere, it needs a server set up with HTTPS. Both [server guides](install.md#on-a-server) include that.
- Every page forbids scripts, styles and frames from anywhere else, so a page can't be made to load someone else's code. Pages aren't kept in the browser's cache.
- The sign-in cookie can't be read by scripts, and on a server it's sent only over HTTPS.
- A change is accepted only from Ledger's own pages, so another website can't make one in your name.

## What leaves the computer

Ledger itself makes no outside connections unless you set up one of the first two.

| What | When | What is sent |
| --- | --- | --- |
| [Email](email.md) | Only after you add an email service | The message and its PDF, through your service |
| [Connections](connections.md) to other accounting software | Only when you connect one, to move in | A request to read. Ledger holds the access key in memory for up to ten minutes, never saves it, and changes nothing there |
| Setup and updates | When you install Ledger, or with the suite's automatic updates | Downloads from GitHub, Python and Node.js. No books are sent |
| Off-site backups | Only after you set them up on a server | Backups, encrypted before they leave |
| Cloud copies from [Central Storage Backup](backups.md#on-a-windows-computer-every-day) | Only after you choose a cloud folder | Backup ZIPs, **not** encrypted |
| [The other business apps](suite.md) | Only after an owner turns it on | Files in a folder on the same computer. [What is in them](suite.md#what-is-shared-and-what-isnt) |

## A record of every change

Each change is written to the history together with the change itself, so neither can be saved without the other. The history holds the person, the time, and the values before and after. It can't be edited in Ledger, and it survives a restore. It also records invitations, role changes, exports, downloaded backups and emails.

Someone with full control of the computer could still change the files directly. Copies in another place are how you'd notice and recover.

## What Ledger doesn't do

- It doesn't encrypt its files, and neither does Central Storage Backup.
- It doesn't check that people own the email address they sign up with.
- It hasn't had an outside security review, or an automated scan of a running copy.
- It doesn't take card numbers or move money, so it holds no payment details to steal. Bills and invoices can still contain private information.

## Your part

- [ ] Turn on BitLocker or Device Encryption in Windows, FileVault on a Mac, or full-disk encryption on Linux.
- [ ] Give each person their own account, in Ledger and in Windows.
- [ ] Turn on two-step sign-in for yourself, then require it under **Settings**.
- [ ] Remove people under **Settings** when they leave.
- [ ] Keep the operating system up to date.
- [ ] Keep a copy of the backups somewhere else, and try a restore. See [Backups](backups.md).
- [ ] Never put the `data` folder in a public place or in Git. The repository ignores it.

Found a problem? [Tell us privately](../SECURITY.md).
