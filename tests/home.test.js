const test = require('node:test')
const assert = require('node:assert/strict')
const {buildReport,monthlyIncome} = require('../src/app.js')
const {documentSums} = require('../src/billing.js')
const {monthStart} = require('../src/charts.js')
Object.assign(globalThis,{buildReport,monthlyIncome,documentSums,monthStart}) // On the page these are shared by every script.
const {homeSummary,homeTrends,cashDays} = require('../src/home.js')

const entry = (id,day,...lines) => ({id,day,lines:lines.map(([code,cents]) => ({code,cents:String(cents)}))})
const doc = (id,kind,due,total,extra={}) => ({id,kind,due,total:String(total),payments:[],credits:[],void_entry:null,...extra})
const books = change => ({
  accounts:[['1000','Asset','Cash'],['1100','Asset'],['2000','Liability'],['2100','Liability'],['4100','Revenue'],['6000','Expense']]
    .map(([code,kind,role]) => ({code,kind,role,name:code,balance:code === '2100' ? '-700' : '0'})),
  entries:[entry(1,'2025-12-31',['1000',5000],['4100',-5000]),entry(2,'2026-01-02',['1100',9000],['4100',-9000]),
    entry(3,'2026-03-02',['6000',700],['2100',-700]),entry(4,'2026-03-20',['1000',900],['4100',-900])],
  documents:[],repeats:[],bank:[],estimates:[],...change})

test('adds up cash and profit through today', () => {
  const s = homeSummary(books(),'2026-03-10')
  assert.deepEqual([s.total,s.month,s.year,s.owed[0].balance,s.fresh],[5000n,-700n,8300n,700n,false])
  assert.equal(homeSummary(books({entries:[]}),'2026-03-10').fresh,true)
})

test('finds what is late, due next and waiting', () => {
  const s = homeSummary(books({
    documents:[doc(1,'invoice','2026-03-09',100),doc(2,'invoice','2026-03-17',200,{payments:[{cents:'50'}]}),doc(3,'invoice','2026-03-18',400),
      doc(4,'invoice','2026-01-01',800,{payments:[{cents:'800'}]}),doc(5,'invoice','2026-01-01',900,{void_entry:9}),doc(6,'bill','2026-03-10',30)],
    repeats:[{kind:'invoice',next:'2026-03-10'},{kind:'bill',next:'2026-03-11'}],bank:[{code:'1000',waiting:2}],
    estimates:[{expires:null},{expires:'2026-03-09'},{document:1},{declined:1}]}),'2026-03-10')
  assert.deepEqual([s.invoices.count,s.invoices.total,s.invoices.late,s.invoices.lateTotal,s.invoices.docs.map(d => d.id)],[3,650n,1,100n,[1,2,3]])
  assert.deepEqual([s.bills.total,s.bills.late,s.repeats,s.waiting.length,s.estimates],[30n,0,[1,0],1,1])
})

test('follows cash from day to day', () => {
  const b = books({entries:[entry(1,'2025-12-31',['1000',5000],['4100',-5000]),entry(2,'2026-03-01',['1000',-1000],['6000',1000]),entry(3,'2026-03-01',['1000',300],['1100',-300]),entry(4,'2026-03-04',['1000',50],['4100',-50])]})
  assert.deepEqual(cashDays(b,'2026-02-28','2026-03-03').map(c => [c.day,c.balance]),[['2026-02-28',5000n],['2026-03-01',4300n],['2026-03-02',4300n],['2026-03-03',4300n]])
})

test('charts the last 12 months, or fewer for new books', () => {
  const start = day => homeTrends(books({entries:[entry(1,day,['1000',500],['4100',-500])]}),'2026-03-10').start
  assert.deepEqual(['2020-05-05','2025-04-02','2025-06-20','2026-03-01'].map(start),['2025-04-01','2025-04-01','2025-06-01','2025-10-01'])
  const t = homeTrends(books(),'2026-03-10')
  assert.deepEqual([t.months,t.income,t.expenses,t.profit],[['2025-10','2025-11','2025-12','2026-01','2026-02','2026-03'],[0n,0n,5000n,9000n,0n,0n,14000n],[0n,0n,0n,0n,0n,700n,700n],[0n,0n,5000n,9000n,0n,-700n,13300n]])
  // Cash starts the day before it first moved, and stops today.
  assert.deepEqual([t.cash[0],t.cash[1],t.cash.at(-1)],[{day:'2025-12-30',balance:0n},{day:'2025-12-31',balance:5000n},{day:'2026-03-10',balance:5000n}])
})

test('ranks where the money went and adds up the rest', () => {
  const accounts = [...books().accounts,...'123456789'.split('').map(n => ({code:'70'+n,kind:'Expense',name:n}))]
  const t = homeTrends(books({accounts,entries:[entry(1,'2026-03-01',...'123456789'.split('').map(n => ['70'+n,Number(n)*10]),['1000',-450])]}),'2026-03-10')
  assert.deepEqual([t.spent.map(a => a.name),t.rest],[['9','8','7','6','5','4','3'],30n])
})

test('home profit ignores an account named Net income', () => {
  const b = books()
  b.accounts.find(a => a.code === '4100').name = 'Net income'
  assert.equal(homeTrends(b,'2026-03-10').profit.at(-1),13300n)
})
