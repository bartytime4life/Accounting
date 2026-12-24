import re
import unittest
from unittest import mock

from src import ledger_pdf
from src.app import connect, initialize, save, snapshot
from src.ledger_pdf import number, render_pdf


class Exports(unittest.TestCase):
    def test_classifications(self):
        db = connect(':memory:')
        self.addCleanup(db.close)
        initialize(db)
        def roles():
            return {a['code']: a['role'] for a in snapshot(db)['accounts']}
        self.assertEqual(roles()['1000'], 'Cash')
        self.assertEqual(roles()['1500'], 'Investing')
        save(db, '/flows', {'2100': 'Financing'})
        self.assertEqual(roles()['2100'], 'Financing')
        with self.assertRaises(ValueError):
            save(db, '/flows', {'2100': 'Operating', '4000': 'Cash'})
        self.assertEqual(roles()['2100'], 'Financing')

    def test_pdf(self):
        self.assertEqual(number('-1234.50'), '($1,234.50)')
        data = dict(title='Cash flow statement', period='All dates', note='Test',
                    headers=['Code', 'Description', 'Amount'],
                    rows=[dict(style='item', values=['1000', 'W'*200, '-123.45'])]*40)
        pdf = render_pdf(data)
        self.assertTrue(pdf.startswith(b'%PDF-'))
        self.assertGreater(len(re.findall(rb'/Type\s*/Page\b', pdf)), 1)
        with self.assertRaises(ValueError):
            render_pdf({})

    def test_pdf_names_the_business_and_shares_of_revenue(self):
        words = []

        class Spy(ledger_pdf.Canvas):
            def drawString(self, x, y, text, *more):
                words.append(text)
                return super().drawString(x, y, text, *more)

            def drawRightString(self, x, y, text, *more):
                words.append(text)
                return super().drawRightString(x, y, text, *more)

        def drawn(title, *rows, **more):
            words.clear()
            with mock.patch.object(ledger_pdf, 'Canvas', Spy):
                return render_pdf(dict(title=title, period='All dates', note='', headers=['Code', 'Description', 'Amount'],
                                       rows=[dict(style=style, values=list(values)) for style, *values in rows], **more))
        rows = [('group', '', 'Revenue', ''), ('item', '4000', 'Sales', '800.00'), ('subtotal', '', 'Total revenue', '800.00'),
                ('item', '6000', 'Rent', '1000.00'), ('item', '6100', 'Supplies', '0.00'), ('total', '', 'Net loss', '-200.00')]
        drawn('Income statement', *rows, business='Acme Studio')
        self.assertEqual(words[0], 'Acme Studio')
        self.assertEqual([w for w in words if '%' in w], ['% OF REVENUE', '100.0%', '100.0%', '125.0%', '\u221225.0%'])
        self.assertIn('($200.00)', words)
        # An account may have the same name as the total.
        drawn('Income statement', ('item', '4000', 'Total revenue', '200.00'), ('item', '4100', 'Service', '600.00'),
              ('subtotal', '', 'Total revenue', '800.00'))
        self.assertEqual([w for w in words if '%' in w], ['% OF REVENUE', '25.0%', '75.0%', '100.0%'])
        # Nothing to compare with, and another report.
        drawn('Income statement', ('subtotal', '', 'Total revenue', '0.00'), ('item', '6000', 'Rent', '1000.00'))
        self.assertEqual((words[0], [w for w in words if '%' in w]), ('Ledger', []))
        drawn('Balance sheet', *rows)
        self.assertFalse([w for w in words if '%' in w])
        self.assertTrue(drawn('Balance sheet', *rows, business='\u200b' * 100))  # A name that takes no room.
        for wrong in (7, 'A' * 101):
            with self.subTest(wrong), self.assertRaises(ValueError):
                drawn('Balance sheet', *rows, business=wrong)
        with self.assertRaises(ValueError):
            drawn('Income statement', ('subtotal', '', 'Total revenue', 'lots'))
