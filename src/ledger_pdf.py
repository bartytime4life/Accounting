"""In-memory financial report downloads."""
import re
from io import BytesIO
from pathlib import Path

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas


for font, filename, fallback in [('Regular', 'arial.ttf', 'Vera.ttf'),
                                  ('Bold', 'arialbd.ttf', 'VeraBd.ttf')]:
    path = Path('C:/Windows/Fonts') / filename
    if not path.exists():
        path = Path('/usr/share/fonts/truetype/dejavu') / fallback.replace('VeraBd', 'DejaVuSans-Bold').replace('Vera.', 'DejaVuSans.')
    if not path.exists():
        path = Path(reportlab.__file__).parent / 'fonts' / fallback
    pdfmetrics.registerFont(TTFont(font, str(path)))


def wrap(value, width, font, size):
    for line in simpleSplit(value, font, size, width):
        while pdfmetrics.stringWidth(line, font, size) > width:
            cut = min(len(line), 100)
            while pdfmetrics.stringWidth(line[:cut], font, size) > width:
                cut -= 1
            yield line[:cut]
            line = line[cut:]
        yield line


def number(value):
    if not value:
        return ''
    if not re.fullmatch(r'-?[0-9]{1,30}\.[0-9]{2}', value):
        raise ValueError('Invalid report amount.')
    whole, fraction = value.lstrip('-').split('.')
    result = '$' + f'{int(whole):,}.{fraction}'
    return f'({result})' if value.startswith('-') else result


def share(value, whole):
    """A part as a percent of the whole, such as 42.1%, or nothing for zero."""
    percent = round(float(value) / float(whole) * 100, 1)
    return f"{chr(0x2212) if percent < 0 else ''}{abs(percent):.1f}%" if float(value) else ''


def render_pdf(data):
    if not isinstance(data, dict) or data.get('title') not in ('Sales tax report', 
            'Trial balance', 'Income statement', 'Balance sheet', 'Cash flow statement',
            'Receivables aging', 'Payables aging'):
        raise ValueError('Invalid report.')
    trial = data['title'] == 'Trial balance'
    headers = ['Code', 'Description'] + (['Debit', 'Credit'] if trial else ['Amount'])
    if (data.get('headers') != headers or not isinstance(data.get('rows'), list)
            or not isinstance(data.get('period'), str) or len(data['period']) > 100
            or not isinstance(data.get('note'), str)
            or not isinstance(data.get('business', ''), str) or len(data.get('business', '')) > 100):
        raise ValueError('Invalid report fields.')

    output = BytesIO()
    pdf = Canvas(output, pagesize=(612, 792))
    pdf.setTitle(data['title'])
    pdf.setAuthor('Ledger')
    edges = [446, 563] if trial else [563]
    business = data.get('business') or 'Ledger'

    def text(x, y, value, font='Regular', size=10, color='#173437', right=False):
        pdf.setFont(font, size)
        pdf.setFillColor(HexColor(color))
        (pdf.drawRightString if right else pdf.drawString)(x, y, value)

    def band(top, height, color):
        pdf.setFillColor(HexColor(color))
        pdf.rect(40, top-height, 532, height, fill=1, stroke=0)

    def rule(x, y, wide=112):
        pdf.setFillColor(HexColor('#173437'))
        pdf.rect(x+4-wide, y, wide, 0.6, fill=1, stroke=0)

    def page():
        text(40, 750, business, 'Bold', min(12, 532/max(1, pdfmetrics.stringWidth(business, 'Bold', 1))), '#087455')
        text(40, 715, data['title'], 'Bold', 23)
        text(40, 693, data['period'] + ' · USD', size=11, color='#526664')
        text(40, 28, 'Ledger    /    Financial reports', size=9)
        text(572, 28, f'Page {pdf.getPageNumber()}', size=9, right=True)
        band(674, 24, '#173437')
        labels = ['', 'Document / days past due', 'Amount'] if data['title'].endswith('aging') else headers
        for x, label in zip([49, 110]+edges, labels):
            text(x, 658, label.upper(), 'Bold', 9, '#ffffff', x in edges)
        if revenue:
            text(440, 658, '% OF REVENUE', 'Bold', 9, '#ffffff', True)
        return 650

    # Each amount on an income statement is also shown as a share of revenue.
    revenue = None
    if data['title'] == 'Income statement':
        revenue = next((r['values'][2] for r in data['rows'] if isinstance(r, dict) and r.get('style') == 'subtotal'
                        and isinstance(r.get('values'), list) and len(r['values']) == 3 and r['values'][1] == 'Total revenue'), None)
        revenue = revenue if isinstance(revenue, str) and number(revenue) and float(revenue) > 0 else None

    y = page()
    for row in data['rows']:
        values = row.get('values') if isinstance(row, dict) else None
        if (not isinstance(values, list) or len(values) != len(headers)
                or not all(isinstance(v, str) for v in values)
                or len(values[0]) > 8 or len(values[1]) > 400
                or not isinstance(row.get('style'), str)):
            raise ValueError('Invalid report row.')
        style = row['style']
        font = 'Bold' if style in ('subtotal', 'total', 'group', 'warning') else 'Regular'
        label = values[1].upper() if style == 'group' else values[1]
        x = 110 if values[0] else 49
        lines = list(wrap(label, (332 if trial else 420)-x, font, 10)) or ['']
        height = 12*len(lines)+12
        if y-height < (88 if style == 'group' else 50):
            pdf.showPage()
            y = page()
        band(y, height, {'total': '#e6f6ef', 'group': '#ebf2f0',
                         'warning': '#ffeade'}.get(style, '#ffffff'))
        text(49, y-16, values[0], size=9, color='#526664')
        for i, line in enumerate(lines):
            text(x, y-16-12*i, line, font)
        for edge, raw in zip(edges, values[2:]):
            value = number(raw)
            size = min(10, (108 if trial else 138)/max(1, pdfmetrics.stringWidth(value, font, 1)))
            # The closing parenthesis hangs past the edge, so the digits stay in line.
            hang = pdfmetrics.stringWidth(')', font, size) if value.endswith(')') else 0
            text(edge+hang, y-16, value, font, size, '#667a78' if value == '$0.00' else '#173437', True)
        if revenue and values[2]:
            text(440, y-16, share(values[2], revenue), font, 9, '#526664', True)
        y -= height
        band(y, 0.5, '#dce4e2')
        # One line above a subtotal, and two under the last total.
        for edge in edges:
            if style == 'subtotal':
                rule(edge, y+height)
            if style == 'total':
                rule(edge, y+2.2)
                rule(edge, y)

    y -= 12
    for line in wrap(data['note'], 518, 'Regular', 9):
        if y < 56:
            pdf.showPage()
            y = page()-10
        text(49, y-12, line, size=9, color='#526664')
        y -= 13
    pdf.save()
    return output.getvalue()
