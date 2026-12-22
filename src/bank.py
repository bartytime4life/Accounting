"""CSV parsing and account-scoped statement reconciliation. Amounts are cents."""
import csv
import re
from datetime import date, datetime, timedelta
from io import StringIO

if __package__:
    from . import sorting
else:
    import sorting


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS statements(
            id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL REFERENCES accounts(code),
            start TEXT NOT NULL, end TEXT NOT NULL, opening INTEGER NOT NULL,
            ending INTEGER NOT NULL, finished TEXT, UNIQUE(code,start)
        );
        CREATE TABLE IF NOT EXISTS bank_rows(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            statement INTEGER NOT NULL REFERENCES statements(id) ON DELETE CASCADE,
            day TEXT NOT NULL, memo TEXT NOT NULL, cents INTEGER NOT NULL,
            ref TEXT NOT NULL, entry INTEGER REFERENCES journal(id),
            UNIQUE(statement,entry)
        );
        CREATE TABLE IF NOT EXISTS opening_items(
            statement INTEGER NOT NULL REFERENCES statements(id) ON DELETE CASCADE,
            entry INTEGER REFERENCES journal(id), PRIMARY KEY(statement,entry)
        );
        -- When one bank line covers several entries, the first is in bank_rows and the others are here.
        CREATE TABLE IF NOT EXISTS bank_extra(
            row INTEGER NOT NULL REFERENCES bank_rows(id) ON DELETE CASCADE,
            entry INTEGER NOT NULL REFERENCES journal(id), PRIMARY KEY(row,entry)
        );
        CREATE VIEW IF NOT EXISTS bank_matches AS
            SELECT id row, statement, entry FROM bank_rows WHERE entry IS NOT NULL
            UNION ALL SELECT x.row, b.statement, x.entry FROM bank_extra x JOIN bank_rows b ON b.id=x.row;
    """)


def cents(raw):
    if not isinstance(raw, str):
        raise ValueError("Enter an amount.")
    value = raw.strip()
    if value.startswith('(') and value.endswith(')'):
        value = '-' + value[1:-1]
    if not re.fullmatch(r'(?:[+-]?\$?|\$[+-])(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{1,2})?', value):
        raise ValueError("Use a USD amount with at most two decimal places.")
    whole, _, part = value.replace(',', '').replace('$', '').lstrip('+-').partition('.')
    if len(whole) > 14:
        raise ValueError("Amount is too large.")
    return (-1 if '-' in value else 1) * (100 * int(whole) + int(part.ljust(2, '0')))


def day(raw, order='MDY'):
    if isinstance(raw, str):
        for fmt in ('%Y-%m-%d', '%m/%d/%Y' if order == 'MDY' else '%d/%m/%Y'):
            try:
                return datetime.strptime(raw.strip(), fmt).date().isoformat()
            except ValueError:
                pass
    raise ValueError("Invalid date. Check the selected date format.")


def parse(raw, order, start, end):
    if not isinstance(raw, str) or order not in ('MDY', 'DMY') or '\x00' in raw:
        raise ValueError("Choose a UTF-8 CSV and a date format.")
    reader = csv.reader(StringIO(raw.lstrip('\ufeff'), newline=''), strict=True)
    headers = [h.strip().lower() for h in next(reader, [])]
    if not headers or len(set(headers)) != len(headers):
        raise ValueError("Provide a CSV header with distinct column names.")

    def column(*aliases):
        return next((headers.index(k) for k in aliases if k in headers), None)

    dt = column('posting date', 'posted date', 'post date', 'date', 'transaction date')
    desc = column('description', 'memo', 'payee', 'details', 'name')
    amount = column('amount', 'transaction amount', 'signed amount')
    debit = column('debit', 'debits', 'withdrawal', 'withdrawals', 'money out')
    credit = column('credit', 'credits', 'deposit', 'deposits', 'money in')
    ref = column('transaction id', 'fitid', 'transaction_id')
    if dt is None or desc is None or (amount is None and None in (debit, credit)):
        raise ValueError("Expected Date, Description and either Amount or Debit and Credit.")
    if amount is not None and (debit is not None or credit is not None):
        raise ValueError("Include only one amount format in the file.")
    rows, seen, refs = [], set(), set()
    for fields in reader:
        if not fields or (len(fields) == 1 and not fields[0].strip()):
            continue
        try:
            if len(fields) != len(headers):
                raise ValueError("Column count differs from the header.")
            posted = day(fields[dt], order)
            if not start <= posted <= end:
                raise ValueError("Outside the statement dates.")
            memo = fields[desc].strip()
            key = fields[ref].strip() if ref is not None else ''
            if not memo or len(memo) > 500 or len(key) > 200:
                raise ValueError("Check description (1–500 characters) and transaction ID (up to 200).")
            if key and key in refs:
                raise ValueError("Repeated transaction ID.")
            refs.add(key)
            if amount is not None:
                value = cents(fields[amount])
            else:
                out, inc = (cents(fields[i].strip() or '0') for i in (debit, credit))
                if min(out, inc) < 0 or (out and inc):
                    raise ValueError("Use one positive debit or credit.")
                value = inc - out
            if not value:
                raise ValueError("Zero transaction amount.")
            identity = (posted, ' '.join(memo.casefold().split()), value)
            rows.append(dict(day=posted, memo=memo, cents=str(value), ref=key,
                             duplicate=identity in seen))
            seen.add(identity)
        except ValueError as error:
            raise ValueError(f"CSV line {reader.line_num} — {error}") from error
    return rows


def prepare(db, code, data, previous):
    start, end = day(data.get('start')), day(data.get('end'))
    opening, ending = cents(data.get('opening')), cents(data.get('ending'))
    if start > end:
        raise ValueError("Statement dates are reversed.")
    if previous:
        if not previous['finished']:
            raise ValueError("Finish or discard the current draft first.")
        if date.fromisoformat(start) - date.fromisoformat(previous['end']) != timedelta(days=1):
            raise ValueError("Start the day after the last statement. Overlapping or skipped periods are blocked.")
        if previous['ending'] != opening:
            raise ValueError("Opening balance must equal the previous ending balance.")
    rows = parse(data.get('csv'), data.get('order'), start, end)
    known = {r[0] for r in db.execute("""SELECT ref FROM bank_rows b JOIN statements s
        ON b.statement=s.id WHERE s.code=? AND ref!=''""", (code,))}
    if any(r['ref'] in known for r in rows):
        raise ValueError("A transaction ID has already been imported for this account.")
    net = sum(int(r['cents']) for r in rows)
    return dict(start=start, end=end, opening=str(opening), ending=str(ending), rows=rows,
                net=str(net), gap=str(ending-opening-net))


def detail(db, s):
    code, sid = s['code'], s['id']
    rows = [dict(r, cents=str(r['cents']), entries=[]) for r in db.execute(
        "SELECT * FROM bank_rows WHERE statement=? ORDER BY day,id", (sid,))]
    index = {r['id']: r for r in rows}
    for r in db.execute("SELECT row,entry FROM bank_matches WHERE statement=? ORDER BY entry", (sid,)):
        index[r['row']]['entries'].append(r['entry'])
    first = not db.execute("SELECT 1 FROM statements WHERE code=? AND end<?", (code,s['start'])).fetchone()
    prior = {r[0] for r in db.execute("""SELECT m.entry FROM bank_matches m JOIN statements t
        ON t.id=m.statement WHERE t.code=? AND t.end<?""", (code,s['start']))}
    baseline = {r[0] for r in db.execute("""SELECT o.entry FROM opening_items o JOIN statements t
        ON t.id=o.statement WHERE t.code=?""", (code,))}
    used = {key for r in rows for key in r['entries']}
    ledger = []
    book = cleared = base = deposits = payments = 0
    for r in db.execute("""SELECT j.id, j.day, j.memo, l.cents FROM journal j JOIN lines l
            ON l.entry=j.id WHERE l.code=? AND j.day<=? ORDER BY j.day,j.id""", (code,s['end'])):
        value, key = r['cents'], r['id']
        book += value
        if key in prior or key in baseline:
            base += value
            if not first:
                continue
        elif key in used:
            cleared += value
        elif value > 0:
            deposits += value
        else:
            payments += value
        ledger.append(dict(r, cents=str(value), opening=key in baseline, matched=key in used))
    gap = s['ending'] - base - cleared
    ready = not gap and base == s['opening'] and all(r['entry'] is not None for r in rows)
    return dict(rows=rows, ledger=ledger, first=first, ready=ready, book=str(book), base=str(base),
                deposits=str(deposits), payments=str(payments), gap=str(gap), cleared=str(base+cleared))


def request(db, data, field=None, amount=None, post=None):
    if not isinstance(data, dict):
        raise ValueError("Invalid statement request.")
    code, action = data.get('code'), data.get('action')
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not isinstance(code, str) or not db.execute(
                "SELECT 1 FROM accounts WHERE code=? AND kind='Asset'", (code,)).fetchone():
            raise ValueError("Choose an asset account.")
        history = list(db.execute("SELECT * FROM statements WHERE code=? ORDER BY end DESC", (code,)))
        latest = history[0] if history else None
        if action in ('preview','import'):
            info = prepare(db, code, data, latest)
            if action == 'preview':
                return info
            if int(info['gap']):
                raise ValueError("The CSV movement does not tie to the statement balances.")
            if any(r['duplicate'] for r in info['rows']) and data.get('keep') is not True:
                raise ValueError("Review repeated transactions before importing.")
            sid = db.execute("INSERT INTO statements(code,start,end,opening,ending) VALUES(?,?,?,?,?)",
                             (code,info['start'],info['end'],info['opening'],info['ending'])).lastrowid
            db.executemany("INSERT INTO bank_rows(statement,day,memo,cents,ref) VALUES(?,?,?,?,?)",
                           ((sid,r['day'],r['memo'],r['cents'],r['ref']) for r in info['rows']))
            return True
        if action == 'state':
            selected = next((s for s in history if s['id']==data.get('id')),latest)
            return dict(history=[dict(s, opening=str(s['opening']),ending=str(s['ending'])) for s in history],
                        id=selected['id'] if selected else None,
                        detail=detail(db,selected) if selected else None)
        if not latest or latest['id'] != data.get('id'):
            raise ValueError("Refresh the latest statement before making changes.")
        sid = latest['id']
        if action == 'reopen' and latest['finished']:
            db.execute("UPDATE statements SET finished=NULL WHERE id=?", (sid,))
            return True
        if latest['finished']:
            raise ValueError("This statement is closed.")
        state = detail(db,latest)
        if action == 'finish':
            if not state['ready']:
                raise ValueError("Clear the opening balance and match every bank row first.")
            db.execute("UPDATE statements SET finished=CURRENT_TIMESTAMP WHERE id=?", (sid,))
        elif action == 'discard':
            db.execute("DELETE FROM statements WHERE id=?", (sid,))
        elif action == 'waiting':
            return sorting.waiting(db,code,state)
        elif action == 'sort':
            sorting.save(db,code,state,data,field,amount,post)
        elif action == 'match':
            keys = data.get('entries', [data.get('entry')])
            if not isinstance(keys,list) or not 1 <= len(keys) <= 200 or len({k for k in keys if type(k) is int}) != len(keys):
                raise ValueError("Choose 1–200 different entries.")
            free = {l['id']:int(l['cents']) for l in state['ledger'] if not l['matched'] and not l['opening']}
            if any(k not in free for k in keys):
                raise ValueError("Choose an available entry on this account.")
            row = next((r for r in state['rows'] if r['id']==data.get('row')),None)
            if not row or row['entry'] or sum(free[k] for k in keys) != int(row['cents']):
                raise ValueError("Select an unmatched bank transaction and entries that add up to the same signed amount.")
            db.execute("UPDATE bank_rows SET entry=? WHERE id=?", (keys[0],row['id']))
            db.executemany("INSERT INTO bank_extra VALUES(?,?)", ((row['id'],k) for k in keys[1:]))
        elif action == 'opening':
            line = next((l for l in state['ledger'] if l['id']==data.get('entry')),None)
            if not line or line['matched']:
                raise ValueError("Choose an available entry on this account.")
            if not state['first'] or line['day'] >= latest['start']:
                raise ValueError("Only earlier postings can clear the first opening balance.")
            if line['opening']:
                db.execute("DELETE FROM opening_items WHERE statement=? AND entry=?", (sid,line['id']))
            else:
                db.execute("INSERT INTO opening_items VALUES(?,?)",(sid,line['id']))
        elif action == 'undo':
            row = next((r['id'] for r in state['rows'] if r['id']==data.get('row')),None)
            db.execute("DELETE FROM bank_extra WHERE row=?", (row,))
            db.execute("UPDATE bank_rows SET entry=NULL WHERE id=?", (row,))
        else:
            raise ValueError("Unknown action.")
        return True
