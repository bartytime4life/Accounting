const test=require('node:test')
const assert=require('node:assert/strict')
const {agingReport,agingExport}=require('../src/aging.js')
const {csvText}=require('../src/app.js')
globalThis.dayLabel=require('../src/charts.js').dayLabel // On the page this is shared by every script.
const cutoff='2024-03-31'
const contacts=[{id:1,name:'Smith',kind:'customer',active:0},{id:2,name:'Smith',kind:'vendor'}]
function makeDoc(days,i) {
  const due=new Date(Date.parse(cutoff)-days*86400000).toISOString().slice(0,10)
  return {id:i+1,contact:1,credits:[],kind:'invoice',number:'INV'+i,day:'2023-01-01',due,total:'100',payments:[]}
}
const documents=[-1,0,1,30,31,60,61,90,91].map(makeDoc)
const books={undone:[],contacts,documents,entries:[{day:cutoff,lines:[{code:'1100',cents:'900'}]}]}

test('due today, leap day and every aging boundary including archived accounts',()=>{
  const r=agingReport(books,'invoice',cutoff)
  assert.deepEqual(r.totals,[200n,200n,200n,200n,100n])
  assert.equal(r.balance,900n)
  assert.equal(r.difference,0n)
  assert.equal(r.groups.length,1)
  assert.throws(()=>agingReport(books,'invoice','2024-02-31'))
})
test('historical payables exclude future bills, later payments and fully paid balances',()=>{
  const bill={...documents[2],kind:'bill',contact:2,payments:[{day:cutoff,cents:'35'},{day:'2024-04-01',cents:'65'}]}
  const r=agingReport({undone:[],contacts,documents:[bill,...documents,{...bill,day:'2024-04-01'},
    {...bill,payments:[{day:cutoff,cents:'100'}]}],
    entries:[{day:cutoff,lines:[{code:'2000',cents:'-70'}]},{day:'2024-04-01',lines:[{code:'2000',cents:'65'}]}]},'bill',cutoff)
  assert.equal(r.balance,65n)
  assert.equal(r.difference,5n)
  assert.equal(r.groups[0].items.length,1)
  assert.equal(r.groups[0].items[0].paid,35n)
})
test('export totals match the screen and the CSV guards text columns',()=>{
  const report=agingReport(books,'invoice',cutoff)
  const decimal=n=>(Number(n)/100).toFixed(2)
  const csv=agingExport(report,'csv',decimal)
  assert.equal(csv.rows.at(-1).values.at(-1),'9.00')
  assert.ok(csv.rows.every(r=>r.values.length===csv.headers.length))
  csv.rows[0].values[0]='=SUM(1)'
  assert.ok(csvText(csv).includes("'=SUM(1)"))
  const pdf=agingExport(report,'pdf',decimal)
  assert.equal(pdf.rows.find(r=>r.style==='total').values[2],'9.00')
})

test('apply voids, credits, refunds and reversed payments only on their effective dates',()=>{
  const next='2024-04-01'
  const data={contacts,documents:[
    {...documents[0],void_entry:20,void_day:next},
    {...documents[1],payments:[{day:cutoff,cents:'80'}],credits:[
      {day:cutoff,cents:'10',refund:'0'},{day:next,cents:'30',refund:'20'}]},
    documents[2]],
    undone:[{day:cutoff,document:3,cents:'60',reversal:21}],
    entries:[{id:19,day:cutoff,lines:[{code:'1100',cents:'150'}]},
      {id:20,day:next,lines:[{code:'1100',cents:'-100'}]},
      {id:21,day:next,lines:[{code:'1100',cents:'60'}]},
      {id:22,day:next,lines:[{code:'1100',cents:'-10'}]}]}
  const before=agingReport(data,'invoice',cutoff)
  assert.deepEqual(before.groups[0].items.map(d=>d.balance),[100n,10n,40n])
  assert.equal(before.difference,0n)
  const after=agingReport(data,'invoice',next)
  assert.deepEqual(after.groups[0].items.map(d=>d.id),[3])
  assert.equal(after.difference,0n)
})
