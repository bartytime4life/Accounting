"""Sends email through any email service that offers SMTP.

An invoice, estimate or statement comes from the server's own address, in the business's name. Replies go to the business.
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
    """Runs inside the caller's transaction. item is an invoice's or estimate's id, or a statement's customer."""
    table = """(id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('invoice','estimate','statement')), item INTEGER NOT NULL,
        recipient TEXT NOT NULL, sent TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, request_id TEXT NOT NULL UNIQUE)"""
    columns = {r["name"] for r in db.execute("PRAGMA table_info(emails)")}
    if not columns:
        db.execute("CREATE TABLE emails" + table)
    elif "document" in columns:  # The first version could only email invoices.
        db.execute("CREATE TABLE emails_new" + table)
        db.execute("INSERT INTO emails_new SELECT id,'invoice',document,recipient,sent,request_id FROM emails")
        db.execute("DROP TABLE emails")
        db.execute("ALTER TABLE emails_new RENAME TO emails")


def rows(db):
    return [dict(r) for r in db.execute("SELECT id,kind,item,recipient,sent FROM emails ORDER BY id")]


def address(value, name=""):
    """An address safe to put in a header."""
    try:
        if not value.isascii():
            raise ValueError
        return Address(" ".join(name.split()), addr_spec=value)
    except (ValueError, IndexError, MessageError):
        raise ValueError(f"{value} isn't an email address Ledger can use.") from None


def prepare(db, obj, field):
    """What to say about an invoice, estimate or statement, and the PDF to attach."""
    if __package__:
        from . import billing, estimating
        from .invoice_pdf import long_date, money, render, render_statement
    else:
        import billing
        import estimating
        from invoice_pdf import long_date, money, render, render_statement
    kind, item, business = obj.get("kind"), obj.get("item"), billing.letterhead(db)
    if not business or not business["email"]:
        raise ValueError("Add your email under Business details first. Your customers' replies go there.")
    pay = f"How to pay:\n{business['payment']}" if business["payment"] else ""
    if kind == "statement":
        found = billing.statement(db, dict(contact=item, date=obj.get("date")), field)
        return dict(business=business, title="Statement", pdf=render_statement(business, found), lines=[
            f"Balance due: {money(found['balance'])} as of {long_date(found['date'])}", pay, "Reply to this email if you have a question."])
    if kind == "estimate":
        row = estimating.find(db, item)
        if row["document"] or row["declined"]:
            raise ValueError("This estimate was declined or already became an invoice.")
        found = estimating.sheet(db, item)
        return dict(business=business, title=f"Estimate {found['number']}", pdf=render(business, found), lines=[
            f"Total: {money(found['total'])}", f"Valid until {long_date(found['due'])}" if found["due"] else "", "Reply to this email to accept it or ask a question."])
    if kind != "invoice":
        raise ValueError("Choose an invoice, estimate or statement to email.")
    found = billing.invoice(db, item)
    if found["void"]:
        raise ValueError("This invoice is void.")
    owed = found["balance"]
    return dict(business=business, title=f"Invoice {found['number']}", pdf=render(business, found), lines=[
        f"Balance due: {money(owed)} by {long_date(found['due'])}" if owed else "This invoice is paid. Thank you.", pay if owed else "",
        "Reply to this email if you have a question."])


def compose(sender, to, note, business, title, lines, pdf):
    name, title = " ".join(business["name"].split()), " ".join(title.split())
    message = EmailMessage()
    message["Subject"] = f"{title} from {name}"
    message["From"] = address(sender, name)
    message["To"] = address(to)
    message["Reply-To"] = address(business["email"], name)
    message["Date"] = formatdate()
    message["Message-ID"] = make_msgid(domain=sender.partition("@")[2])
    message.set_content("\n\n".join(filter(None, ["Hello,", f"{title} from {name} is attached.", note, *lines, name])) + "\n")
    message.add_attachment(pdf, maintype="application", subtype="pdf", filename=re.sub(r'[\\/:*?"<>|]', "-", f"{title}.pdf"))
    return message


def plain(sender, to, subject, text):
    """A message from Ledger itself."""
    message = EmailMessage()
    message["Subject"], message["From"], message["To"] = " ".join(subject.split()), address(sender, "Ledger"), address(to)
    message["Date"], message["Message-ID"] = formatdate(), make_msgid(domain=sender.partition("@")[2])
    message.set_content(text + "\n")
    return message


def test(sender, to):
    return plain(sender, to, "Test email from Ledger", "Email is set up. Ledger can now send it.")


def reset(sender, to, link):
    return plain(sender, to, "Reset your Ledger password", f"""Someone asked to reset the password for this email address on Ledger. To choose a new one, open this link within one hour:

{link}

If it wasn't you, ignore this email. Your password hasn't changed.""")


def invitation(sender, to, person, company, role, link):
    person, company = " ".join(person.split()), " ".join(company.split())
    return plain(sender, to, f"{person} invited you to {company} on Ledger", f"""{person} invited you to the books of {company} on Ledger as {role}.

To accept, open this link within 7 days. It works once:

{link}

If you weren't expecting this, ignore this email.""")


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
