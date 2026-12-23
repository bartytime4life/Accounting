"""Invoices and statements as PDFs, for the business to send to its customers."""
from io import BytesIO

from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

if __package__:
    from . import quantities
    from .ledger_pdf import wrap
else:
    import quantities
    from ledger_pdf import wrap

LEFT, RIGHT, BOTTOM = 48, 564, 60
INK, SOFT, GREEN, RED = "#173437", "#526664", "#087455", "#a03d4d"
MONTHS = "January February March April May June July August September October November December".split()


def money(cents):
    return f"${cents // 100:,}.{cents % 100:02}"


def long_date(value):
    return f"{MONTHS[int(value[5:7]) - 1]} {int(value[8:])}, {value[:4]}"


def short_date(value):
    return f"{MONTHS[int(value[5:7]) - 1][:3]} {int(value[8:])}, {value[:4]}"


def percent(rate):
    return f"{rate // 10000}.{rate % 10000:04}".rstrip("0").rstrip(".") + "%"


class Sheet:
    """Pages with the business's name at the top. columns: (x, label, right-aligned) for its table."""

    def __init__(self, business, title, short, columns):
        self.business, self.short, self.columns = business, short, columns
        self.output = BytesIO()
        self.pdf = Canvas(self.output, pagesize=(612, 792))
        self.pdf.setTitle(title)
        self.pdf.setAuthor(business["name"])

    def text(self, x, y, value, font="Regular", size=10, color=INK, right=False):
        self.pdf.setFont(font, size)
        self.pdf.setFillColor(HexColor(color))
        (self.pdf.drawRightString if right else self.pdf.drawString)(x, y, value)

    def block(self, x, y, value, width, font="Regular", size=10, color=INK):
        """Draw wrapped text, keeping its line breaks. Returns where the next line goes."""
        for part in value.splitlines():
            for line in wrap(part, width, font, size) if part.strip() else [""]:
                self.text(x, y, line, font, size, color)
                y -= size * 1.4
        return y

    def rule(self, y):
        self.pdf.setFillColor(HexColor("#dce4e2"))
        self.pdf.rect(LEFT, y, RIGHT - LEFT, 0.7, fill=1, stroke=0)

    def heads(self, y):
        for x, label, right in self.columns:
            self.text(x, y, label, "Bold", 8.5, SOFT, right)
        self.rule(y - 8)
        return y - 24

    def next_page(self):
        self.foot()
        self.pdf.showPage()
        name = next(wrap(self.business["name"], 170, "Bold", 10))
        self.text(LEFT, 740, f"{name} · {self.short}", "Bold", 10)
        return 712

    def foot(self):
        self.text(RIGHT, 32, f"Page {self.pdf.getPageNumber()}", size=8.5, color=SOFT, right=True)

    def top(self, word, facts, label, customer):
        """Who it's from, what it is and who it's for. facts: (label, value, color)."""
        business = self.business
        y = self.block(LEFT, 740, business["name"], 300, "Bold", 17) - 2
        contact = "\n".join(filter(None, (business["address"], business["email"], business["phone"])))
        y = self.block(LEFT, y, contact, 300, size=9.5, color=SOFT)
        self.text(RIGHT, 738, word, "Bold", 21, GREEN, True)
        right = 714
        for name, value, color in facts:
            for i, line in enumerate(wrap(value, 130, "Bold", 9.5)):
                if not i:
                    self.text(424, right, name, size=9.5, color=SOFT, right=True)
                self.text(RIGHT, right, line, "Bold", 9.5, color, True)
                right -= 15
        y = min(y, right) - 22
        self.text(LEFT, y, label, "Bold", 8.5, SOFT)
        y = self.block(LEFT, y - 16, customer["party"], 330, "Bold", 11)
        y = self.block(LEFT, y, "\n".join(filter(None, (customer["address"], customer["email"]))), 330, size=9.5, color=SOFT)
        return y - 24

    def rows(self, y, items, draw, height):
        """Draw each item under the column heads, starting a new page when one doesn't fit."""
        for i, item in enumerate(items):
            full = y - height(item) - (0 if i else 24) < BOTTOM
            if full or not i:
                y = self.heads(self.next_page() if full else y)
            y = draw(y, item)
            self.rule(y + 3)
            y -= 14
        return y

    def balance(self, y, label, cents):
        self.pdf.setFillColor(HexColor("#e6f6ef"))
        self.pdf.roundRect(250, y - 12, RIGHT - 250, 32, 5, fill=1, stroke=0)
        self.text(262, y, label, "Bold", 11, GREEN)
        self.text(RIGHT - 12, y, money(cents), "Bold", 13, GREEN, True)
        return y - 50

    def how_to_pay(self, y):
        lines = [line for part in self.business["payment"].splitlines()
                 for line in (wrap(part, RIGHT - LEFT, "Regular", 10) if part.strip() else [""])]
        if not lines:
            return
        if y - 14 * min(len(lines), 6) - 16 < BOTTOM:
            y = self.next_page()
        self.text(LEFT, y, "HOW TO PAY", "Bold", 8.5, SOFT)
        y -= 16
        for line in lines:
            if y < BOTTOM:
                y = self.next_page()
            self.text(LEFT, y, line)
            y -= 14

    def finish(self):
        self.foot()
        self.pdf.save()
        return self.output.getvalue()


def render(business, invoice):
    """business: name, address, email, phone, payment. invoice: see billing.invoice() or estimating.sheet()."""
    estimate = invoice.get("estimate")
    sheet = Sheet(business, f"{'Estimate' if estimate else 'Invoice'} {invoice['number']}", invoice["number"],
                  ((LEFT, "DESCRIPTION", False), (350, "QTY", True), (455, "PRICE", True), (RIGHT, "AMOUNT", True)))
    facts = [("Number", invoice["number"], INK), ("Date" if estimate else "Issued", long_date(invoice["issued"]), INK)]
    if invoice["due"]:
        facts.append(("Valid until" if estimate else "Due", long_date(invoice["due"]), INK))
    if invoice["void"] or not invoice["balance"]:
        facts.append(("Status", "Void", RED) if invoice["void"] else ("Status", "Credited" if invoice["credited"] == invoice["total"] else "Paid", INK))
    y = sheet.top("ESTIMATE" if estimate else "INVOICE", facts, "FOR" if estimate else "BILL TO", invoice)

    def lines(item):
        return list(wrap(item["description"], 250, "Regular", 10))

    def draw(y, item):
        for x, value in ((350, quantities.show(item, ",")), (455, money(item["price"])), (RIGHT, money(quantities.amount(item)))):
            sheet.text(x, y, value, right=True)
        for line in lines(item):
            sheet.text(LEFT, y, line)
            y -= 14
        return y
    y = sheet.rows(y, invoice["items"], draw, lambda item: 14 * len(lines(item)))

    totals = []
    if invoice["tax_name"]:
        totals += [("Subtotal", money(invoice["total"] - invoice["tax"])),
                   (f"{invoice['tax_name']} ({percent(invoice['tax_rate'])})", money(invoice["tax"]))]
    if not estimate:
        totals.append(("Total", money(invoice["total"])))
    if invoice["credited"]:
        totals.append(("Credits", "-" + money(invoice["credited"])))
    if invoice["paid"]:
        totals.append(("Paid", "-" + money(invoice["paid"])))
    if y - 20 * len(totals) - 40 < BOTTOM:
        y = sheet.next_page()
    y -= 4
    for label, value in totals:
        for line in wrap(label, 190, "Regular", 10):
            sheet.text(440, y, line, color=SOFT, right=True)
            y -= 13
        sheet.text(RIGHT, y + 13, value, right=True)
        y -= 6
    y = sheet.balance(y - 8, "Estimated total (USD)" if estimate else "Balance due (USD)", invoice["balance"])
    if invoice["balance"] and not estimate:
        sheet.how_to_pay(y)
    return sheet.finish()


def render_statement(business, statement):
    """Everything one customer still owes. statement: see billing.statement()."""
    credited = any(item["credited"] for item in statement["invoices"])
    sheet = Sheet(business, f"Statement for {statement['party']}", f"Statement, {short_date(statement['date'])}",
                  ((LEFT, "INVOICE", False), (170, "ISSUED", False), (240, "DUE", False), (392, "AMOUNT", True),
                   (478, "PAID / CREDITED" if credited else "PAID", True), (RIGHT, "BALANCE", True)))
    y = sheet.top("STATEMENT", [("Date", long_date(statement["date"]), INK)], "FOR", statement)

    def number(item):
        return list(wrap(item["number"], 114, "Bold", 9))

    def height(item):
        return 13 * max(len(number(item)), 2 if item["late"] else 1)

    def draw(y, item):
        for i, line in enumerate(number(item)):
            sheet.text(LEFT, y - 13 * i, line, "Bold", 9)
        sheet.text(170, y, short_date(item["issued"]), size=9)
        sheet.text(240, y, short_date(item["due"]), size=9)
        if item["late"]:
            sheet.text(240, y - 13, f"{item['late']:,} day{'' if item['late'] == 1 else 's'} late", size=8.5, color=RED)
        for x, value in ((392, item["total"]), (478, item["paid"] + item["credited"]), (RIGHT, item["total"] - item["paid"] - item["credited"])):
            sheet.text(x, y, money(value), size=9, right=True)
        return y - height(item)
    y = sheet.rows(y, statement["invoices"], draw, height)

    if y - 100 < BOTTOM:
        y = sheet.next_page()
    y -= 6
    for i, (label, cents) in enumerate(statement["aging"]):
        x = LEFT + 96 + 105 * i
        sheet.text(x, y, label.upper(), "Bold", 7.5, SOFT, True)
        sheet.text(x, y - 15, money(cents), size=9, color=RED if i and cents else INK, right=True)
    y = sheet.balance(y - 52, "Total due (USD)", statement["balance"])
    sheet.how_to_pay(y)
    return sheet.finish()
