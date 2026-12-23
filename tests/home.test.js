const test = require('node:test')
const assert = require('node:assert/strict')
const {buildReport} = require('../src/app.js')
const {documentSums} = require('../src/billing.js')
Object.assign(globalThis,{buildReport,documentSums}) // On the page these are shared by every script.
const {homeSummary} = require('../src/home.js')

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

test('finds what is late, due soon and waiting', () => {
  const s = homeSummary(books({
    documents:[doc(1,'invoice','2026-03-09',100),doc(2,'invoice','2026-03-17',200,{payments:[{cents:'50'}]}),doc(3,'invoice','2026-03-18',400),
      doc(4,'invoice','2026-01-01',800,{payments:[{cents:'800'}]}),doc(5,'invoice','2026-01-01',900,{void_entry:9}),doc(6,'bill','2026-03-10',30)],
    repeats:[{kind:'invoice',next:'2026-03-10'},{kind:'bill',next:'2026-03-11'}],bank:[{code:'1000',waiting:2}],
    estimates:[{expires:null},{expires:'2026-03-09'},{document:1},{declined:1}]}),'2026-03-10')
  assert.deepEqual([s.invoices.count,s.invoices.total,s.invoices.late,s.invoices.lateTotal,s.invoices.soon.map(d => d.id)],[3,650n,1,100n,[1,2]])
  assert.deepEqual([s.bills.total,s.bills.late,s.repeats,s.waiting.length,s.estimates],[30n,0,[1,0],1,1])
})
