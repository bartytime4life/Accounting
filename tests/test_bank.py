import unittest
from pathlib import Path

from src import app, bank, bankfiles


class Reconcile(unittest.TestCase):
    def setUp(self):
        self.db = app.connect(':memory:')
        self.addCleanup(self.db.close)
        app.initialize(self.db)
        self.sample = dict(start='2026-01-01', end='2026-01-31', opening='0', ending='1160.25',
                           order='MDY', csv=(Path(__file__).parent/'fixtures'/'bank-example.csv').read_text())
        self.seq = 0

    def run_bank(self, action, **args):
        return bank.request(self.db, dict({'code': '1000', 'action': action, 'id': 1}, **args))

    def post(self, day, value, code='1000'):
        self.seq += 1
        debit, credit = (code,'3000') if value > 0 else ('6000',code)
        app.save(self.db, '/entries', dict(date=day, description='Example', request_id=str(self.seq),
                 lines=[dict(code=debit, debit=str(abs(value)), credit=''),
                        dict(code=credit, credit=str(abs(value)), debit='')]))
        return self.db.execute("SELECT max(id) FROM journal").fetchone()[0]

    def test_preview_and_import_do_not_post(self):
        preview = self.run_bank('preview', **self.sample)
        self.assertEqual(preview['net'],'116025')
        self.assertEqual(preview['rows'][0]['memo'],'Client payment, invoice 101')
        self.assertFalse(self.run_bank('state')['history'])
        self.run_bank('import', **self.sample)
        self.assertEqual(len(self.run_bank('state')['detail']['rows']),3)
        self.assertFalse(app.snapshot(self.db)['entries'])
        with self.assertRaises(ValueError):
            self.run_bank('import', **self.sample)

    def test_formats(self):
        rows, _ = bankfiles.read('\ufeffPosting Date,Memo,Debit,Credit\n31/01/2026,Fee,2.40,\n'
                          '01/01/2026,Sale,,"$1,000.25"', 'DMY','2026-01-01','2026-01-31')
        self.assertEqual([r['cents'] for r in rows],['-240','100025'])
        self.assertEqual(bank.cents('($1,003.50)'), -100350)

    def test_reject_bad_data(self):
        for raw in ['Date,Description,Amount\n01/12/2026,Sale,1.005',
                    'Date,Description,Amount\n02/01/2026,Sale,20',
                    'Date,Memo,Debit,Credit\n01/02/2026,Sale,2,10',
                    'Date,Memo,Amount\n01/01/2026,Bad,12,00',
                    'Date,Description,Amount\n01/01/2026,Bad,0',
                    'Date,Description,Amount,Transaction ID\n01/01/2026,A,1,X\n01/02/2026,B,2,X']:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.run_bank('preview', **dict(self.sample,csv=raw))
        with self.assertRaises(ValueError):
            self.run_bank('import', **dict(self.sample,ending='100'))
        self.assertFalse(self.run_bank('state')['history'])

    def test_identical_rows_and_offsetting_unmatched_items(self):
        file = dict(self.sample, csv='Date,Memo,Amount\n01/01/2026,FEE,-2\n01/01/2026,Fee,-2\n01/02/2026,Refund,4',ending='0')
        with self.assertRaises(ValueError):
            self.run_bank('import', **file)
        self.run_bank('import', keep=True, **file)
        with self.assertRaises(ValueError):
            self.run_bank('finish')
        self.run_bank('discard')
        self.assertEqual(self.run_bank('state')['history'],[])

    def test_carry_forward_and_controlled_reopen(self):
        start = self.post('2025-12-01',100)
        check = self.post('2025-12-20',-30)
        self.run_bank('import', **dict(self.sample, opening='100', ending='1260.25'))
        self.run_bank('opening',entry=start)
        for row,n in enumerate([1250.50,-80.25,-10],1):
            self.run_bank('match',row=row,entry=self.post('2026-01-05',n))
        d = self.run_bank('state')['detail']
        self.assertEqual((d['payments'],d['book'],d['gap']),('-3000','123025','0'))
        self.run_bank('finish')
        with self.assertRaises(ValueError):
            self.post('2026-01-31',50)
        self.post('2026-01-31',50,'1010')
        feb = dict(start='2026-02-01',end='2026-02-28',opening='1260.25',ending='1230.25',
                   csv='Date,Memo,Amount,Transaction ID\n02/03/2026,Check,-30,EX-4',order='MDY')
        for change in [dict(start='2026-01-31'),dict(opening='1'),dict(csv=feb['csv'].replace('EX-4','EX-1'))]:
            with self.assertRaises(ValueError):
                self.run_bank('import',**dict(feb,**change))
        self.run_bank('import',**feb)
        self.run_bank('match',id=2,row=4,entry=check)
        self.run_bank('finish',id=2)
        self.assertEqual(self.run_bank('state',id=2)['detail']['gap'],'0')
        with self.assertRaises(ValueError):
            self.run_bank('reopen',id=1)
        self.run_bank('reopen',id=2)
        self.run_bank('undo',id=2,row=4)
        self.assertFalse(self.run_bank('state',id=2)['detail']['ready'])

    def test_one_deposit_covers_several_entries(self):
        self.run_bank('import', **dict(self.sample,csv='Date,Memo,Amount\n01/05/2026,Deposit,97\n01/06/2026,Fee,-10',ending='87'))
        checks = [self.post('2026-01-04',60),self.post('2026-01-04',40),self.post('2026-01-04',-3)]
        other, elsewhere, late = self.post('2026-01-05',-10), self.post('2026-01-05',37,'1010'), self.post('2026-02-01',37)
        for entries in ([],checks[:2],checks+checks[:1],[checks[0],elsewhere],[checks[0],late],'12',[None],[str(k) for k in checks],[[1]]):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                self.run_bank('match',row=1,entries=entries)
        self.run_bank('match',row=1,entries=checks)
        d = self.run_bank('state')['detail']
        self.assertEqual([r['entries'] for r in d['rows']],[checks,[]])
        self.assertEqual((d['cleared'],d['gap'],d['ready']),('9700','-1000',False))
        for key in checks: # Each is used up, including the ones after the first.
            with self.assertRaisesRegex(ValueError,'available'):
                self.run_bank('match',row=2,entries=[key])
        self.run_bank('undo',row=1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM bank_matches').fetchone()[0],0)
        self.run_bank('match',row=1,entries=checks)
        self.run_bank('match',row=2,entry=other)
        self.run_bank('finish')
        # Next month, none of them is outstanding.
        self.run_bank('import',start='2026-02-01',end='2026-02-28',opening='87',ending='124',order='MDY',
                      csv='Date,Memo,Amount\n02/02/2026,Sale,37')
        d = self.run_bank('state',id=2)['detail']
        self.assertEqual((d['base'],[l['id'] for l in d['ledger']]),('8700',[late]))
        self.run_bank('match',id=2,row=3,entry=late)
        self.run_bank('discard',id=2)
        self.run_bank('reopen')
        self.run_bank('discard')
        self.assertEqual(self.db.execute('SELECT count(*) FROM bank_extra').fetchone()[0],0)

    def test_wrong_amount_account_date_or_reused_entry(self):
        self.run_bank('import', **self.sample)
        for n,day,code in [(10,'2026-01-01','1000'),(-10,'2026-01-01','1010'),(-10,'2026-02-01','1000')]:
            key = self.post(day,n,code)
            with self.assertRaises(ValueError):
                self.run_bank('match',row=3,entry=key)
        key = self.post('2026-01-01',-10)
        self.run_bank('match',row=3,entry=key)
        with self.assertRaises(ValueError):
            self.run_bank('match',row=3,entry=key)
