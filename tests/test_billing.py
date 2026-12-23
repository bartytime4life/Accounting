import sqlite3
import unittest
from datetime import date
from tempfile import TemporaryDirectory

from src import app, bank, billing, tenancy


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

    def three_invoices(self):
        for i,number in enumerate(('101','102','103')):
            app.save(self.db,'/documents',dict(self.invoice,number=number,date=f'2024-01-0{i+1}',request_id=number))

    def test_one_payment_covers_several_invoices(self):
        self.three_invoices()
        pay = dict(code='1000',date='2024-01-10',request_id='check',reference='1234',
                   applies=[dict(document=1,amount='30.50'),dict(document=2,amount='30.50'),dict(document=3,amount='9')])
        app.save(self.db,'/payments',pay)
        self.assertEqual(self.balances(),{'1000':7000,'1100':2150,'4100':-9150})
        books = app.snapshot(self.db)
        self.assertEqual([[(p['id'],p['cents'],p['reference']) for p in d['payments']] for d in books['documents']],
                         [[(4,'3050','1234')],[(4,'3050','1234')],[(4,'900','1234')]])
        self.assertEqual(books['entries'][0]['memo'],'Payment · invoices 101, 102, 103 · Example client')
        customer = books['documents'][0]['contact']
        self.assertEqual(billing.statement(self.db,dict(contact=customer,date=date.today().isoformat()),app.field)['balance'],2150)
        # The bank shows one deposit, and it matches the one entry.
        bank.request(self.db,dict(code='1000',action='import',start='2024-01-01',end='2024-01-31',opening='0',
                                  ending='70',order='MDY',csv='Date,Memo,Amount\n01/12/2024,Deposit,70'))
        bank.request(self.db,dict(code='1000',id=1,action='match',row=1,entry=4))
        bank.request(self.db,dict(code='1000',id=1,action='undo',row=1))
        bank.request(self.db,dict(code='1000',id=1,action='match',row=1,entry=4))
        bank.request(self.db,dict(code='1000',id=1,action='finish'))
        with self.assertRaisesRegex(ValueError,'cannot be voided'):
            app.save(self.db,'/void',dict(document=2,date='2024-02-01',request_id='void'))

    def test_one_payment_covers_several_bills(self):
        for number in ('7','8'):
            app.save(self.db,'/documents',dict(self.bill,number=number,request_id=number))
        app.save(self.db,'/payments',dict(code='1000',date='2024-01-10',request_id='check',
                 applies=[dict(document=1,amount='10'),dict(document=2,amount='10')]))
        self.assertEqual(self.balances(),{'1000':-2000,'6100':2000})

    def test_payment_already_in_journal_covers_several_invoices(self):
        self.three_invoices()
        app.save(self.db,'/entries',dict(date='2024-01-05',description='Deposit',request_id='manual',
                 lines=[dict(code='1000',debit='40',credit=''),dict(code='1100',debit='',credit='40')]))
        before = self.balances()
        with self.assertRaisesRegex(ValueError,'add up'):
            app.save(self.db,'/payments',dict(existing=4,applies=[dict(document=1,amount='30.50'),dict(document=2,amount='9')]))
        link = dict(existing=4,applies=[dict(document=1,amount='30.50'),dict(document=2,amount='9.50')])
        app.save(self.db,'/payments',link)
        self.assertEqual(self.balances(),before)
        with self.assertRaisesRegex(ValueError,'unused'):
            app.save(self.db,'/payments',dict(existing=4,applies=[dict(document=3,amount='40')]))

    def test_split_payment_is_all_or_nothing(self):
        self.three_invoices()
        app.save(self.db,'/documents',dict(self.invoice,number='201',party='Someone else',request_id='201'))
        app.save(self.db,'/documents',self.bill)
        pay = dict(code='1000',date='2024-01-02',request_id='check')
        one = dict(document=1,amount='1')
        for applies,message in [([],'1–200'),('1','1–200'),([one]*2,'once'),([one,dict(document=4,amount='1')],'one customer'),
                                ([one,dict(document=5,amount='1')],'one customer'),([one,dict(document=2,amount='30.51')],'balance of invoice 102'),
                                ([one,dict(document=2,amount='0')],'invoice 102'),([one,dict(document=3,amount='1')],'issue date of invoice 103'),
                                ([one,dict(document=99,amount='1')],'Unknown'),([one,7],'Choose a document')]:
            with self.subTest(applies=applies), self.assertRaisesRegex(ValueError,message):
                app.save(self.db,'/payments',dict(pay,applies=applies))
        self.assertEqual(self.db.execute('SELECT count(*) FROM payments').fetchone()[0],0)
        self.assertEqual(len(app.snapshot(self.db)['entries']),5)

    def test_long_list_keeps_a_short_description(self):
        for i in range(30):
            app.save(self.db,'/documents',dict(self.invoice,number=f'INV-2024-{i}',request_id=str(i)))
        app.save(self.db,'/payments',dict(code='1000',date='2024-01-10',request_id='check',
                 applies=[dict(document=i+1,amount='1') for i in range(30)]))
        self.assertEqual(app.snapshot(self.db)['entries'][0]['memo'],'Payment · 30 invoices · Example client')

    def test_books_with_one_document_per_payment_are_upgraded(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        store = tenancy.Store(temp.name)
        user = dict(id=store.register('owner@example.com','Owner','a long enough password'),name='Owner',email='owner@example.com')
        company = store.create_company(user,'Example')
        db = store.books(company,user,'/test')
        self.addCleanup(db.close)
        db.executescript("""DROP TABLE payments; CREATE TABLE payments(
            id INTEGER PRIMARY KEY REFERENCES journal(id), document INTEGER NOT NULL REFERENCES documents(id),
            code TEXT NOT NULL REFERENCES accounts(code), cents INTEGER NOT NULL CHECK(cents>0),
            reference TEXT COLLATE NOCASE, UNIQUE(document,reference))""")
        tenancy.install_audit(db)
        app.save(db,'/documents',self.invoice)
        app.save(db,'/payments',self.payment)
        before = app.snapshot(db)
        for _ in range(2):
            store.prepare(store.books_dir / f'{company}.sqlite3')
        self.assertEqual(app.snapshot(db),before)
        app.save(db,'/documents',dict(self.invoice,number='102',request_id='second'))
        app.save(db,'/payments',dict(code='1000',date='2024-01-11',request_id='both',
                 applies=[dict(document=1,amount='20.50'),dict(document=3,amount='30.50')]))
        tenancy.verify(db)
        self.assertEqual(db.execute("SELECT count(*) FROM audit WHERE item='payments' AND change='INSERT'").fetchone()[0],3)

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
