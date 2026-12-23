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


def render_pdf(data):
    if not isinstance(data, dict) or data.get('title') not in ('Sales tax report', 
            'Trial balance', 'Income statement', 'Balance sheet', 'Cash flow statement',
            'Receivables aging', 'Payables aging'):
        raise ValueError('Invalid report.')
    trial = data['title'] == 'Trial balance'
    headers = ['Code', 'Description'] + (['Debit', 'Credit'] if trial else ['Amount'])
    if (data.get('headers') != headers or not isinstance(data.get('rows'), list)
            or not isinstance(data.get('period'), str) or len(data['period']) > 100
            or not isinstance(data.get('note'), str)):
        raise ValueError('Invalid report fields.')

    output = BytesIO()
    pdf = Canvas(output, pagesize=(612, 792))
    pdf.setTitle(data['title'])
    pdf.setAuthor('Ledger')
    edges = [446, 563] if trial else [563]

    def text(x, y, value, font='Regular', size=10, color='#173437', right=False):
        pdf.setFont(font, size)
        pdf.setFillColor(HexColor(color))
        (pdf.drawRightString if right else pdf.drawString)(x, y, value)

    def band(top, height, color):
        pdf.setFillColor(HexColor(color))
        pdf.rect(40, top-height, 532, height, fill=1, stroke=0)

    def page():
        text(40, 750, 'LEDGER    /    USD', 'Bold', 10, '#087455')
        text(40, 715, data['title'], 'Bold', 23)
        text(40, 693, data['period'], size=11)
        text(40, 28, 'Ledger    /    Financial reports', size=9)
        text(572, 28, f'Page {pdf.getPageNumber()}', size=9, right=True)
        band(674, 24, '#173437')
        labels = ['', 'Document / days past due', 'Amount'] if data['title'].endswith('aging') else headers
        for x, label in zip([49, 110]+edges, labels):
            text(x, 658, label.upper(), 'Bold', 9, '#ffffff', x in edges)
        return 650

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
        band(y, height, {'total': '#d7f2e6', 'group': '#ebf2f0',
                         'subtotal': '#f5f8f7', 'warning': '#ffeade'}.get(style, '#ffffff'))
        text(49, y-16, values[0], size=9, color='#526664')
        for i, line in enumerate(lines):
            text(x, y-16-12*i, line, font)
        for edge, raw in zip(edges, values[2:]):
            value = number(raw)
            size = min(10, (108 if trial else 138)/max(1, pdfmetrics.stringWidth(value, font, 1)))
            text(edge, y-16, value, font, size, right=True)
        y -= height
        band(y, 0.5, '#dce4e2')

    y -= 12
    for line in wrap(data['note'], 518, 'Regular', 9):
        if y < 64:
            pdf.showPage()
            y = page()-10
        text(49, y-12, line, size=9, color='#526664')
        y -= 13
    pdf.save()
    return output.getvalue()
