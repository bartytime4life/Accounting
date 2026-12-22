import re
import unittest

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
