import sqlite3
import unittest

from src import app, contacts


class Contacts(unittest.TestCase):
    def setUp(self):
        self.db = app.connect(':memory:')
        self.addCleanup(self.db.close)
        app.initialize(self.db)
        self.vendor = dict(kind='vendor',name='Office Co',terms=30,email='office@example.com')
        self.bill = dict(kind='bill',number='B1',party='Office Co',date='2025-01-01',
                         due='2025-01-31',request_id='one',
                         items=[dict(description='Pens',price='2',quantity='1',code='6100')])

    def test_directory_and_rename(self):
        app.save(self.db,'/contacts',self.vendor)
        app.save(self.db,'/contacts',dict(self.vendor,kind='customer'))
        with self.assertRaises(ValueError):
            app.save(self.db,'/contacts',dict(self.vendor,name='OFFICE CO'))
        app.save(self.db,'/documents',self.bill)
        app.save(self.db,'/contacts',dict(self.vendor,id=1,name='New Office'))
        with self.assertRaises(sqlite3.IntegrityError):
            app.save(self.db,'/documents',dict(self.bill,party='New Office',request_id='two'))
        state = app.snapshot(self.db)
        self.assertEqual(state['documents'][0]['party'],'Office Co')
        self.assertEqual(state['documents'][0]['contact'],1)
        self.assertEqual(len(state['entries']),1)
        self.assertEqual(next(c['terms'] for c in state['contacts'] if c['id']==1),30)

    def test_archived_vendor_can_receive_payments(self):
        app.save(self.db,'/documents',self.bill)
        app.save(self.db,'/contacts',dict(self.vendor,id=1,active=False))
        with self.assertRaises(ValueError):
            app.save(self.db,'/documents',dict(self.bill,number='B2',request_id='two'))
        app.save(self.db,'/payments',dict(document=1,date='2025-01-12',amount='1',code='1000',request_id='pay'))
        app.save(self.db,'/contacts',dict(self.vendor,id=1,active=True))
        app.save(self.db,'/documents',dict(self.bill,number='B2',request_id='two'))
        self.assertEqual(len(app.snapshot(self.db)['contacts']),1)

    def test_old_schema_migrates_once(self):
        db = app.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE documents(id INTEGER PRIMARY KEY,kind TEXT,number TEXT COLLATE NOCASE,
                party TEXT COLLATE NOCASE,due TEXT,total INTEGER);
            CREATE UNIQUE INDEX vendor_no ON documents(party,number) WHERE kind='bill';
            INSERT INTO documents VALUES(1,'bill','A','Smith','2025-01-01',100);
            INSERT INTO documents VALUES(2,'bill','B','SMITH','2025-01-02',300);
            INSERT INTO documents VALUES(3,'invoice','A','Smith','2025-01-01',200);
        """)
        contacts.initialize(db)
        contacts.initialize(db)
        ids = [r[0] for r in db.execute('SELECT contact FROM documents ORDER BY id')]
        self.assertEqual(ids[0],ids[1])
        self.assertNotEqual(ids[0],ids[2])
        self.assertEqual(db.execute('SELECT count(*) FROM contacts').fetchone()[0],2)

    def test_validate_contact(self):
        for changes in [dict(name=' '),dict(terms=-1),dict(terms=366),dict(email='no-at'),
                        dict(id=999),dict(kind='wrong')]:
            with self.assertRaises(ValueError):
                app.save(self.db,'/contacts',dict(self.vendor,**changes))
        self.assertFalse(app.snapshot(self.db)['contacts'])
