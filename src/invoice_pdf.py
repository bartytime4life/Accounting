"""An invoice as a PDF, for the business to send to its customer."""
from io import BytesIO

from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

if __package__:
    from .ledger_pdf import wrap
else:
    from ledger_pdf import wrap

LEFT, RIGHT, BOTTOM = 48, 564, 60
INK, SOFT, GREEN = "#173437", "#526664", "#087455"


def money(cents):
    return f"${cents // 100:,}.{cents % 100:02}"


def long_date(value):
    months = "January February March April May June July August September October November December".split()
    return f"{months[int(value[5:7]) - 1]} {int(value[8:])}, {value[:4]}"


def percent(rate):
    return f"{rate // 10000}.{rate % 10000:04}".rstrip("0").rstrip(".") + "%"


def render(business, invoice):
    """business: name, address, email, phone, payment. invoice: see billing.invoice()."""
    output = BytesIO()
    pdf = Canvas(output, pagesize=(612, 792))
    pdf.setTitle(f"Invoice {invoice['number']}")
    pdf.setAuthor(business["name"])

    def text(x, y, value, font="Regular", size=10, color=INK, right=False):
        pdf.setFont(font, size)
        pdf.setFillColor(HexColor(color))
        (pdf.drawRightString if right else pdf.drawString)(x, y, value)

    def block(x, y, value, width, font="Regular", size=10, color=INK):
        """Draw wrapped text, keeping its line breaks. Returns where the next line goes."""
        for part in value.splitlines():
            for line in wrap(part, width, font, size) if part.strip() else [""]:
                text(x, y, line, font, size, color)
                y -= size * 1.4
        return y

    def rule(y):
        pdf.setFillColor(HexColor("#dce4e2"))
        pdf.rect(LEFT, y, RIGHT - LEFT, 0.7, fill=1, stroke=0)

    def heads(y):
        for x, label, right in ((LEFT, "DESCRIPTION", False), (350, "QTY", True), (455, "PRICE", True), (RIGHT, "AMOUNT", True)):
            text(x, y, label, "Bold", 8.5, SOFT, right)
        rule(y - 8)
        return y - 24

    def next_page():
        foot()
        pdf.showPage()
        name = next(wrap(business["name"], 170, "Bold", 10))
        text(LEFT, 740, f"{name} · {invoice['number']}", "Bold", 10)
        return 712

    def foot():
        text(RIGHT, 32, f"Page {pdf.getPageNumber()}", size=8.5, color=SOFT, right=True)

    # Who it's from, and which invoice it is.
    y = block(LEFT, 740, business["name"], 300, "Bold", 17) - 2
    contact = "\n".join(filter(None, (business["address"], business["email"], business["phone"])))
    y = block(LEFT, y, contact, 300, size=9.5, color=SOFT)
    text(RIGHT, 738, "INVOICE", "Bold", 21, GREEN, True)
    status = "Void" if invoice["void"] else "Paid" if not invoice["balance"] else None
    right = 714
    for label, value in (("Number", invoice["number"]), ("Issued", long_date(invoice["issued"])), ("Due", long_date(invoice["due"])),
                         *((("Status", status),) if status else ())):
        for i, line in enumerate(wrap(value, 130, "Bold", 9.5)):
            if not i:
                text(424, right, label, size=9.5, color=SOFT, right=True)
            text(RIGHT, right, line, "Bold", 9.5, "#a03d4d" if value == "Void" else INK, True)
            right -= 15

    y = min(y, right) - 22
    text(LEFT, y, "BILL TO", "Bold", 8.5, SOFT)
    y = block(LEFT, y - 16, invoice["party"], 330, "Bold", 11)
    y = block(LEFT, y, "\n".join(filter(None, (invoice["address"], invoice["email"]))), 330, size=9.5, color=SOFT)

    y -= 24
    for i, item in enumerate(invoice["items"]):
        lines = list(wrap(item["description"], 250, "Regular", 10))
        full = y - 14 * len(lines) - (0 if i else 24) < BOTTOM
        if full or not i:
            y = heads(next_page() if full else y)
        for x, value in ((350, f"{item['quantity']:,}"), (455, money(item["price"])), (RIGHT, money(item["quantity"] * item["price"]))):
            text(x, y, value, right=True)
        for line in lines:
            text(LEFT, y, line)
            y -= 14
        rule(y + 3)
        y -= 14

    totals = []
    if invoice["tax_name"]:
        totals += [("Subtotal", money(invoice["total"] - invoice["tax"])),
                   (f"{invoice['tax_name']} ({percent(invoice['tax_rate'])})", money(invoice["tax"]))]
    totals.append(("Total", money(invoice["total"])))
    if invoice["paid"]:
        totals.append(("Paid", "-" + money(invoice["paid"])))
    if y - 20 * len(totals) - 40 < BOTTOM:
        y = next_page()
    y -= 4
    for label, value in totals:
        lines = list(wrap(label, 190, "Regular", 10))
        for line in lines:
            text(440, y, line, color=SOFT, right=True)
            y -= 13
        text(RIGHT, y + 13, value, right=True)
        y -= 6
    y -= 8
    pdf.setFillColor(HexColor("#e6f6ef"))
    pdf.roundRect(250, y - 12, RIGHT - 250, 32, 5, fill=1, stroke=0)
    text(262, y, "Balance due (USD)", "Bold", 11, GREEN)
    text(RIGHT - 12, y, money(invoice["balance"]), "Bold", 13, GREEN, True)
    y -= 50

    if business["payment"] and invoice["balance"]:
        lines = [line for part in business["payment"].splitlines() for line in (wrap(part, RIGHT - LEFT, "Regular", 10) if part.strip() else [""])]
        if y - 14 * min(len(lines), 6) - 16 < BOTTOM:
            y = next_page()
        text(LEFT, y, "HOW TO PAY", "Bold", 8.5, SOFT)
        y -= 16
        for line in lines:
            if y < BOTTOM:
                y = next_page()
            text(LEFT, y, line)
            y -= 14
    foot()
    pdf.save()
    return output.getvalue()
