# Run Ledger on your own server

These steps put Ledger online for a pilot. They assume a Linux server that you control and that is always on. For Windows, use [the Windows guide](server-windows.md).

## Before you start

- **A domain name** you can edit, such as `ledger.yourcompany.com`.
- **Ports 80 and 443** reachable from the internet. At home, forward them on your router and check that your internet plan allows it.
- **An encrypted disk.** Ledger does not encrypt its files. Choose full-disk encryption when installing Linux, or use a provider that encrypts disks.
- **Docker** with the Compose plugin. Follow [Docker's instructions](https://docs.docker.com/engine/install/).
- **Automatic security updates** for the operating system, and SSH that accepts keys instead of passwords.

## Set it up

1. Add a DNS **A** record pointing your chosen name to the server's public IP address.
2. On the server, get the code and create the settings file. If the repository is private, first give the server a read-only [deploy key](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys#deploy-keys) and use its SSH address. Replace `REPOSITORY` with the address under **Code** on the repository page.

   ```sh
   git clone REPOSITORY ledger
   cd ledger/deploy
   cp .env.example .env
   chmod 600 .env
   ```

3. Edit `.env`. Set `LEDGER_DOMAIN` to your name, without `https://`. Leave the off-site settings for later.
4. Start Ledger. The first start takes a few minutes and gets an HTTPS certificate.

   ```sh
   docker compose up -d --build
   docker compose ps
   ```

   Wait until `ledger` shows `healthy`, then open `https://` and your name. If the page doesn't load, run `docker compose logs caddy`. The usual causes are DNS that hasn't updated yet or a closed port.
5. Create your account. Open the link it prints within an hour and choose a password.

   ```sh
   docker compose exec ledger python src/online.py add-user you@example.com "Your Name"
   ```

## Add pilot businesses

Run the same `add-user` command for each business owner and send them their link privately. They add their own company and invite their own staff under **Settings**. Nobody else can sign up while `LEDGER_SIGNUP=invite`.

If someone forgets their password and [email](email.md) isn't set up:

```sh
docker compose exec ledger python src/online.py reset-password person@example.com
```

If someone lost their phone and their recovery codes, first confirm who they are by phone or in person. Then run:

```sh
docker compose exec ledger python src/online.py turn-off-two-step person@example.com
```

Turn on two-step sign-in for yourself under **All companies**, and ask each owner to require it under **Settings** before entering real records.

To let businesses connect their old accounting software, follow [connections](connections.md). Importing from files works without it.

To let Ledger email invoices, password resets and invitations, follow [email](email.md).

## Set up off-site backups

Ledger backs up changed books daily, but those copies are on the same server. Do this before anyone enters real records.

1. Create a private bucket with any S3-compatible storage provider, and an access key that can use only that bucket.
2. Fill in the last four settings in `.env`. Make a long random `RESTIC_PASSWORD` and also save it in your password manager.
3. Prepare the storage once, then make the first copy.

   ```sh
   docker compose run --rm offsite init
   docker compose exec -T ledger python src/online.py back-up
   docker compose run --rm offsite backup /backups
   ```

4. Run `crontab -e` and add this line to repeat it every night at 2 AM. Change the path to match yours.

   ```text
   0 2 * * * cd /home/you/ledger/deploy && (docker compose exec -T ledger python src/online.py back-up; docker compose run --rm -T offsite backup /backups) >> "$HOME/ledger-backup.log" 2>&1
   ```

Check `docker compose run --rm offsite snapshots` each week. A backup you haven't checked may not be there. Look in `ledger-backup.log`, in your home folder, for **Backup failed** as well. When one company's backup fails, the others are still copied.

## Update Ledger

```sh
cd ledger
git pull
cd deploy
docker compose exec -T ledger python src/online.py back-up
docker compose build --pull ledger
docker compose pull caddy
docker compose up -d
```

People see an error for a few seconds while it restarts. Books upgrade themselves when first opened.

## Recover after losing the server

Practice this once before the pilot.

1. Set up a new server with steps 1 to 3 above and the **same** off-site settings in `.env`. Don't start Ledger yet.
2. Bring back the backups, rebuild the data and start.

   ```sh
   docker compose build ledger
   docker compose run --rm --no-deps ledger true
   docker compose run --rm offsite restore latest --target /
   docker compose run --rm --no-deps ledger python src/online.py recover
   docker compose up -d
   ```

If something in the backups is damaged, `recover` brings back everything else and ends with **RECOVERY IS NOT COMPLETE** and a list. [Troubleshooting](troubleshooting.md#after-an-incomplete-recovery) says how to put it right.

Everything since the last off-site copy is lost, so run it more often if a day is too much to re-enter. To undo a mistake in one company, use **Settings → Backups** instead.

## Remove Ledger

First let every business [export its books](uninstall.md#save-your-books-first), and copy the backups somewhere you'll keep them:

```sh
cd ledger/deploy
docker compose exec -T ledger python src/online.py back-up
docker compose cp ledger:/backups ~/ledger-backups
docker compose down
```

That stops Ledger and keeps the books, the backups and the certificates in Docker volumes. To delete them for good as well:

```sh
docker compose down -v --rmi all
```

Then remove the nightly line with `crontab -e`, delete the `ledger` folder, close ports 80 and 443, and remove the DNS record. Delete the off-site bucket when nobody needs those backups.

## Never do this

- `docker compose down -v` deletes the books, the backups and the certificates. `docker compose down` without `-v` is safe.
- Don't run two copies of Ledger on the same data.
- Don't publish port 8766. Caddy is the only way in.
