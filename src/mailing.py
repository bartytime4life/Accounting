"""Emails an invoice to a customer through any email service that offers SMTP.

The email comes from the server's own address, in the business's name. Replies go to the business.
"""
import re
import smtplib
import ssl
from email.errors import MessageError
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

SETTINGS = ("LEDGER_MAIL_HOST", "LEDGER_MAIL_USER", "LEDGER_MAIL_PASSWORD", "LEDGER_MAIL_FROM")


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS emails(id INTEGER PRIMARY KEY, document INTEGER NOT NULL REFERENCES documents(id),
        recipient TEXT NOT NULL, sent TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, request_id TEXT NOT NULL UNIQUE)""")


def rows(db):
    return [dict(r) for r in db.execute("SELECT id,document,recipient,sent FROM emails ORDER BY id")]


def address(value, name=""):
    """An address safe to put in a header."""
    try:
        if not value.isascii():
            raise ValueError
        return Address(" ".join(name.split()), addr_spec=value)
    except (ValueError, IndexError, MessageError):
        raise ValueError(f"{value} isn't an email address Ledger can use.") from None


def compose(sender, business, invoice, to, note, pdf):
    """business: see billing.letterhead(). invoice: see billing.invoice()."""
    if __package__:
        from .invoice_pdf import long_date, money
    else:
        from invoice_pdf import long_date, money
    if not business["email"]:
        raise ValueError("Add your email under Business details first. Your customers' replies go there.")
    name, number = " ".join(business["name"].split()), " ".join(invoice["number"].split())
    due = f"Balance due: {money(invoice['balance'])} by {long_date(invoice['due'])}" if invoice["balance"] else "This invoice is paid. Thank you."
    pay = f"How to pay:\n{business['payment']}" if invoice["balance"] and business["payment"] else ""
    message = EmailMessage()
    message["Subject"] = f"Invoice {number} from {name}"
    message["From"] = address(sender, name)
    message["To"] = address(to)
    message["Reply-To"] = address(business["email"], name)
    message["Date"] = formatdate()
    message["Message-ID"] = make_msgid(domain=sender.partition("@")[2])
    message.set_content("\n\n".join(filter(None, [
        "Hello,", f"Invoice {number} from {name} is attached.", note, due, pay, "Reply to this email if you have a question.", name])) + "\n")
    message.add_attachment(pdf, maintype="application", subtype="pdf", filename=re.sub(r'[\\/:*?"<>|]', "-", f"Invoice {number}.pdf"))
    return message


def test(sender, to):
    message = EmailMessage()
    message["Subject"], message["From"], message["To"] = "Test email from Ledger", address(sender, "Ledger"), address(to)
    message["Date"], message["Message-ID"] = formatdate(), make_msgid(domain=sender.partition("@")[2])
    message.set_content("Email is set up. Ledger can now send invoices.\n")
    return message


class Mailer:
    def __init__(self, host, user, password, sender, port=587, daily=100):
        self.host, self.user, self.password, self.port, self.daily = host, user, password, port, daily
        self.sender = str(address(sender).addr_spec)

    def send(self, message):
        """Hand the message to the email service. The connection is always encrypted before signing in."""
        secure, step = ssl.create_default_context(), "connecting"
        try:
            with (smtplib.SMTP_SSL(self.host, self.port, timeout=20, context=secure) if self.port == 465
                  else smtplib.SMTP(self.host, self.port, timeout=20)) as server:
                if self.port != 465:
                    server.starttls(context=secure)
                server.login(self.user, self.password)
                step = "sending"
                server.send_message(message)
                step = "sent"
        except (smtplib.SMTPException, OSError) as error:
            if step == "sent":
                return  # Only saying goodbye failed.
            raise ValueError(explain(error, step)) from None


def explain(error, step):
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        return "The email service refused that address. Check it and try again."
    if isinstance(error, smtplib.SMTPAuthenticationError):
        return "The email service didn't accept Ledger's sign-in. Ask whoever runs this server to check its email settings."
    if isinstance(error, smtplib.SMTPResponseException):
        return f"The email service didn't accept this email (code {error.smtp_code}). Nothing was sent."
    if step == "sending":  # It may have been accepted just before the connection was lost.
        return "The connection was lost while sending, so this may or may not have gone out. Check with your customer before sending it again."
    return "Ledger couldn't reach the email service. Nothing was sent. Try again in a few minutes."


def configured(setting):
    """A Mailer from the server's settings, or None when email isn't set up."""
    found = [setting(name) for name in SETTINGS]
    if not any(found):
        return None
    if not all(found):
        raise ValueError(f"To send email, also set {', '.join(n for n, v in zip(SETTINGS, found) if not v)}.")
    try:
        port, daily = int(setting("LEDGER_MAIL_PORT") or 587), int(setting("LEDGER_MAIL_DAILY") or 100)
    except ValueError:
        raise ValueError("LEDGER_MAIL_PORT and LEDGER_MAIL_DAILY must be whole numbers.") from None
    return Mailer(*found, port, daily)
