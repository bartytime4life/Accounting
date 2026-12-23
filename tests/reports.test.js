const test = require('node:test')
const assert = require('node:assert/strict')
const {buildReport, presetDates, monthlyIncome} = require('../src/app.js')

function post(day, debit, credit, cents) {
  return {day, lines:[{code:debit, cents:String(cents)}, {code:credit, cents:String(-cents)}]}
}

const books = {
  accounts:['Asset','Liability','Equity','Revenue','Expense','Equity'].map((kind,i) => ({kind, code:String(i)})),
  entries:[
    post('2025-01-01','0','2',10000),
    post('2025-12-31','0','3',501),
    post('2026-01-01','0','3',2000),
    post('2026-01-15','5','0',300),
    post('2026-01-31','4','1',501),
    post('2026-02-01','4','0',3000)
  ]
}

test('balance sheet carries earnings and deducts draws without future postings', () => {
  const r = buildReport(books,'','2026-01-31')
  assert.equal(r.income,2000n)
  assert.equal(r.totals.Asset,12201n)
  assert.equal(r.totals.Liability,501n)
  assert.equal(r.totals.Equity,11700n)
  assert.equal(r.accounts[5].amount,-300n)
  assert.equal(r.difference,0n)
  assert.equal(r.accounts.reduce((sum,a) => sum+a.balance,0n),0n)
})

test('income includes both boundaries and excludes equity movements', () => {
  const r = buildReport(books,'2026-01-01','2026-01-31')
  assert.equal(r.entries.length,3)
  assert.equal(r.income,1499n)
  assert.equal(r.totals.Revenue,2000n)
  assert.equal(r.totals.Expense,501n)
})

test('loss, open ranges, empty dates and invalid periods', () => {
  assert.equal(buildReport(books,'2026-02-01').income,-3000n)
  assert.equal(buildReport(books).totals.Equity,8700n)
  assert.equal(buildReport(books,'2026-01-31','2026-01-31').income,-501n)
  assert.equal(buildReport(books,'','2024-12-31').entries.length,0)
  assert.throws(() => buildReport(books,'2026-02-01','2026-01-31'), RangeError)
})

test('presets use local calendar dates including leap days and year transitions', () => {
  const jan = new Date(2026,0,1,23,45)
  assert.equal(presetDates('Last month',jan).start,'2025-12-01')
  assert.equal(presetDates('Last year end',jan).end,'2025-12-31')
  assert.equal(presetDates('Year to date',jan).end,'2026-01-01')
  assert.equal(presetDates('Last month end',new Date(2024,2,1)).end,'2024-02-29')
})

test('large balances preserve cents and an imbalance stays visible', () => {
  const r = buildReport({...books, entries:[{day:'2026-01-01',lines:[
    {code:'0',cents:'9007199254740993'}, {code:'1',cents:'-9007199254740992'}
  ]}]})
  assert.equal(r.difference,1n)
})

test('income by month adds up to the income statement', () => {
  const {months,rows} = monthlyIncome(books,'2025-12-15','2026-03-10')
  assert.deepEqual(months,['2025-12','2026-01','2026-02','2026-03'])
  const row = label => rows.find(r => r.label === label).amounts
  assert.deepEqual(row('Total revenue'),[501n,2000n,0n,0n,2501n])
  assert.deepEqual(row('Total expenses'),[0n,501n,3000n,0n,3501n])
  assert.deepEqual(row('Net income'),[501n,1499n,-3000n,0n,-1000n])
  assert.equal(row('Net income').at(-1),buildReport(books,'2025-12-15','2026-03-10').income)
})

test('income by month uses the entries when a date is open, and refuses too many months', () => {
  assert.deepEqual(monthlyIncome(books).months.length,14)
  assert.deepEqual(monthlyIncome(books,'2027-01-01','2027-02-01').months,[])
  assert.equal(monthlyIncome(books,'0001-01-01').rows,null)
})
