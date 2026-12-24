const test = require('node:test')
const assert = require('node:assert/strict')
const {buildReport,cashFlow,financialRows,exportData,csvText,entryText,searchWords} = require('../src/app.js')
globalThis.dayLabel = require('../src/charts.js').dayLabel // On the page this is shared by every script.
const accounts = [
  ['1000','Checking','Asset','Cash'],['1010','Till','Asset','Cash'],
  ['1500','Equipment','Asset','Investing'],['2000','Loan','Liability','Financing'],
  ['4000','Sales','Revenue','Operating'],['6000','Rent','Expense','Operating']
].map(([code,name,kind,role])=>({code,name,kind,role}))
const entries = []
function add(day, memo, amounts) {
  entries.push({day,memo,id:entries.length+1,lines:Object.entries(amounts).map(([code,n])=>({code,cents:String(n)}))})
}
add('2025-12-31','Borrowing',{1000:100000,2000:-100000})
add('2026-01-01','Transfer',{1000:-3000,1010:3000})
add('2026-01-02','Noncash purchase',{1500:5000,2000:-5000})
add('2026-01-03','Sales, "January"',{1000:12345,4000:-12345})
add('2026-01-31','Split',{1000:-9000,1500:3000,6000:5000,2000:1000})
add('2026-02-01','Future',{1000:300,4000:-300})
test('opening balances are beginning cash, not activity', () => {
  const start = {day:'2026-06-30',id:1,opening:true,lines:[{code:'1000',cents:'10000'},{code:'2000',cents:'-10000'}]}
  const flow = cashFlow({accounts,entries:[start]},'2026-01-01','2026-12-31')
  assert.equal(flow.opening,10000n)
  assert.equal(flow.closing,10000n)
  assert.ok([...flow.groups.values()].every(g => !g.length))
  assert.equal(cashFlow({accounts,entries:[start]},'2026-01-01','2026-06-29').opening,0n)
})

const books = {accounts,entries}
const dates = ['2026-01-01','2026-01-31']
const flow = cashFlow(books,...dates)
const report = buildReport(books,...dates)

test('opening cash, boundaries, split payments and reconciliation',()=>{
  assert.equal(flow.opening,100000n)
  assert.equal(flow.closing,103345n)
  const rows = financialRows(5,report,flow)
  assert.deepEqual(rows.filter(r=>r.style==='subtotal').map(r=>r.amount),[7345n,-3000n,-1000n,3345n])
  assert.deepEqual(rows.filter(r=>r.entry).map(r=>r.entry),[4,5,5,5])
})
test('mixed entries and unknown classifications remain visible',()=>{
  const extra = {id:7,day:dates[0],memo:'Trade-in',lines:[
    {code:'1000',cents:'-900'},{code:'1500',cents:'1000'},{code:'2000',cents:'-100'}]}
  const result = cashFlow({accounts:accounts.map(a=>a.code==='4000'?{...a,role:'Review'}:a),entries:[...entries,extra]},...dates)
  assert.deepEqual(result.groups.get('Review').map(r=>r.amount),[12345n,-900n])
  assert.equal(result.closing,102445n)
})
test('CSV escapes text, preserves signed cents and uses the selected report rows',()=>{
  const data = exportData('Cash flow statement','January',financialRows(5,report,flow))
  const csv = csvText(data)
  assert.ok(csv.includes('Sales, ""January""'))
  assert.ok(csv.includes('"-50.00"'))
  assert.ok(csv.includes('"Ending cash","1033.45"'))
  assert.ok(!csv.includes('Future'))
  const trial = exportData('Trial balance','January',financialRows(2,report))
  assert.deepEqual(trial.rows.at(-1).values.slice(2),['163.45','163.45'])
  trial.rows[0].values[1]='=1+1'
  assert.ok(csvText(trial).includes("'=1+1"))
})

if (process.argv.includes('--sample')) {
  const fs = require('node:fs')
  for (const [i,title] of ['Trial balance','Balance sheet','Income statement','Cash flow statement'].entries()) {
    const rows = financialRows(i+2,i<2?buildReport(books,'',dates[1]):report,flow)
    const data = exportData(title,i<2?'Through Jan 31, 2026':'From Jan 1, 2026 through Jan 31, 2026',rows)
    fs.writeFileSync('exports/'+i+'.json',JSON.stringify(data))
    fs.writeFileSync('exports/'+i+'.csv',csvText(data))
  }
}

test('journal search finds descriptions, accounts and amounts', () => {
  const names = new Map(accounts.map(a => [a.code,a.name]))
  const found = query => entries.filter(e => searchWords(query).every(w => entryText(e,names).includes(w))).map(e => e.memo)
  assert.deepEqual(found('JANUARY'),['Sales, "January"'])
  assert.deepEqual(found('$1,000.00'),['Borrowing'])
  assert.deepEqual(found('90.00 rent'),['Split'])
  assert.deepEqual(found('2026-01 till'),['Transfer'])
  assert.deepEqual(found('Jan 2026 till'),['Transfer']) // As the page writes it.
  assert.deepEqual(found('#6'),['Future'])
  assert.deepEqual(found('rent borrowing'),[])
  assert.equal(found('  ').length,entries.length)
})
