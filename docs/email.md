# Email from Ledger

Ledger sends invoices, estimates, statements, password reset links and invitations through an email service you choose. Without one, people download invoices, and you make reset links on the server. Any service that offers SMTP works, such as Resend, Postmark, Mailgun or Amazon SES. You need the web domain that Ledger runs on.

1. Create an account with the service and add your domain. It shows a few DNS records. Add them where you manage your domain, then wait for the service to say the domain is verified.
2. Find the service's SMTP details, and create a key or password for Ledger that can only send.
3. Add these settings, with your own values. On Windows, edit `C:\ProgramData\Ledger\settings.env`. On Linux, add them to `deploy/connections.env`.

   ```
   LEDGER_MAIL_HOST=smtp.example.com
   LEDGER_MAIL_USER=the user name the service gives you
   LEDGER_MAIL_PASSWORD=the key or password
   LEDGER_MAIL_FROM=invoices@your-domain.com
   ```

   Ledger uses port 587. If the service says 465, also add `LEDGER_MAIL_PORT=465`. Other ports work if they accept STARTTLS.
4. Restart Ledger, then send yourself a test.

   Windows, from `C:\Program Files\Ledger`: `.\ledger test-email you@example.com`

   Linux: `docker compose exec ledger python src/online.py test-email you@example.com`

Each business then adds its own email under **Invoices → Business details**. Its customers see the business's name with your address, and their replies go to the business.

Ledger stops at 100 emails in any 24 hours, or 50 for one company. Set `LEDGER_MAIL_DAILY` to match your plan with the service. Keep `LEDGER_SIGNUP=invite` while email is on, so strangers can't send from your domain.
