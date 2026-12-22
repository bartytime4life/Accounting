import sqlite3
import unittest

from src import app, bank


class Billing(unittest.TestCase):
    def setUp(self):
        self.db = app.connect(':memory:')
        self.addCleanup(self.db.close)
        app.initialize(self.db)
        self.invoice = dict(kind='invoice', number='101', party='Example client',
                            date='2024-01-01', due='2024-01-15', request_id='inv',
                            items=[dict(code='4100', description='Service', quantity='3', price='10.15'),
                                   dict(code='4100', description='Extra', quantity='1', price='0.05')])
        self.bill = dict(self.invoice,kind='bill',party='Vendor',request_id='bill',
                         items=[dict(code='6100', description='Stationery', quantity='2', price='5')])
        self.payment = dict(document=1, code='1000', date='2024-01-10', request_id='pay',
                            amount='10', reference='ABC')

    def balances(self):
        books = app.snapshot(self.db)
        for entry in books['entries']:
            self.assertEqual(sum(int(l['cents']) for l in entry['lines']),0)
        return {a['code']:int(a['balance']) for a in books['accounts'] if int(a['balance'])}

    def test_invoice_partial_and_full_receipt(self):
        app.save(self.db,'/documents',self.invoice)
        self.assertEqual(self.balances(),{'1100':3050,'4100':-3050})
        app.save(self.db,'/payments',self.payment)
        self.assertEqual(self.balances(),{'1000':1000,'1100':2050,'4100':-3050})
        app.save(self.db,'/payments',dict(self.payment,amount='20.50',request_id='last',reference='DEF'))
        doc = app.snapshot(self.db)['documents'][0]
        self.assertEqual(len(doc['items']),2)
        self.assertEqual([p['cents'] for p in doc['payments']],['1000','2050'])
        self.assertEqual(self.balances(),{'1000':3050,'4100':-3050})

    def test_bill_payment_matches_bank(self):
        app.save(self.db,'/documents',self.bill)
        self.assertEqual(self.balances(),{'2000':-1000,'6100':1000})
        app.save(self.db,'/payments',self.payment)
        self.assertEqual(self.balances(),{'1000':-1000,'6100':1000})
        data = dict(code='1000',id=1)
        bank.request(self.db,dict(data,action='import',start='2024-01-01',end='2024-01-31',
                                  opening='0',ending='-10',order='MDY',
                                  csv='Date,Memo,Amount\n01/12/2024,Payment,-10'))
        bank.request(self.db,dict(data,action='match',row=1,entry=2))
        bank.request(self.db,dict(data,action='finish'))
        app.save(self.db,'/documents',dict(self.invoice,number='102'))
        with self.assertRaisesRegex(ValueError,'reconciled'):
            app.save(self.db,'/payments',dict(self.payment,document=3,request_id='closed'))
        self.assertEqual(len(app.snapshot(self.db)['entries']),3)

    def test_existing_payment_only_linked_once(self):
        app.save(self.db,'/documents',self.invoice)
        app.save(self.db,'/entries',dict(date='2024-01-05',description='Existing payment',request_id='manual',
                 lines=[dict(code='1000',debit='10',credit=''),dict(code='1100',debit='',credit='10')]))
        original = self.balances()
        app.save(self.db,'/payments',dict(document=1,existing=2))
        self.assertEqual(self.balances(),original)
        self.assertEqual(len(app.snapshot(self.db)['entries']),2)
        with self.assertRaises(ValueError):
            app.save(self.db,'/payments',dict(document=1,existing=2))

    def test_invalid_and_duplicate_payments_roll_back(self):
        app.save(self.db,'/documents',self.invoice)
        for changes in [dict(amount='30.51'),dict(code='1100'),dict(date='2023-12-31'),
                        dict(date='9999-01-01'),dict(amount='0'),dict(amount='1.005')]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                app.save(self.db,'/payments',dict(self.payment,**changes))
        app.save(self.db,'/payments',self.payment)
        for changes in [dict(request_id='other'),dict(reference='second')]:
            with self.assertRaises(sqlite3.IntegrityError):
                app.save(self.db,'/payments',dict(self.payment,**changes))
        self.assertEqual(len(app.snapshot(self.db)['entries']),2)

    def test_duplicate_numbers_and_items(self):
        app.save(self.db,'/documents',self.invoice)
        with self.assertRaises(sqlite3.IntegrityError):
            app.save(self.db,'/documents',dict(self.invoice,request_id='retry'))
        for changes in [dict(items=[]),dict(due='2023-01-01'),dict(items=self.bill['items']),
                        dict(items=[dict(self.invoice['items'][0],quantity='-1')])]:
            with self.assertRaises(ValueError):
                app.save(self.db,'/documents',dict(self.invoice,**changes))
        app.save(self.db,'/documents',self.bill)
        app.save(self.db,'/documents',dict(self.bill,party='Second vendor',request_id='other'))
        with self.assertRaises(sqlite3.IntegrityError):
            app.save(self.db,'/documents',dict(self.bill,party='vendor',request_id='repeat'))
        self.assertEqual(len(app.snapshot(self.db)['entries']),3)
