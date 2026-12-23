const test = require('node:test')
const assert = require('node:assert/strict')
const {contractorTotals,contractorCsv} = require('../src/contacts.js')

const pay = (id,day,cents,code='1000') => ({id,day,cents:String(cents),code})
const bill = (id,contact,payments,extra={}) => ({id,kind:'bill',number:'B'+id,contact,payments,credits:[],void_entry:null,...extra})
const entry = (id,day,memo,cents,extra={}) => ({id,day,memo,lines:[{code:'1000',cents:String(cents)},{code:'6000',cents:String(-cents)}],...extra})
const vendor = (id,name,contractor=1) => ({id,kind:'vendor',name,contractor,address:'1 Elm St\nAustin',email:''})
const books = change => ({accounts:[{code:'1000',kind:'Asset',role:'Cash'},{code:'2100',kind:'Liability',role:'Operating'},{code:'6000',kind:'Expense',role:'Operating'}],
  contacts:[vendor(1,'Ann Lee'),vendor(2,'Oak Supply',0),{id:3,kind:'customer',name:'Cafe',contractor:0}],documents:[],entries:[],reversals:[],...change})

test('contractor totals count payments by the date paid and keep cards apart',() => {
  const found = contractorTotals(books({documents:[
    bill(10,1,[pay(11,'2025-12-31',5000),pay(12,'2026-01-01',150000),pay(13,'2026-06-01',70000,'2100')]),
    bill(20,1,[pay(21,'2026-03-01',60000)],{credits:[{id:22,day:'2026-04-01',refund:'10000',refund_entry:23},{id:24,day:'2026-04-02',refund:'0',refund_entry:null}]}),
    bill(30,1,[pay(31,'2026-05-01',9000,'2100')],{credits:[{id:32,day:'2026-05-02',refund:'4000',refund_entry:33}]}),
    bill(40,2,[pay(41,'2026-03-01',200000)]),
    {...bill(50,3,[pay(51,'2026-03-01',900000)]),kind:'invoice'}]}),2026)
  const [ann] = found.chosen
  assert.equal(found.chosen.length,1)
  assert.deepEqual([ann.paid,ann.card],[200000n,75000n])
  assert.deepEqual(ann.payments.map(p => p.cents),[150000n,60000n,-10000n,9000n,-4000n,70000n])
  assert.deepEqual(found.others.map(v => v.name),['Oak Supply'])
})

test('the 1099 amount depends on the year',() => {
  assert.deepEqual([2025,2026].map(y => contractorTotals(books(),y).limit),[60000n,200000n])
})

test('bank payments that name a contractor are listed when no bill has them',() => {
  const {loose} = contractorTotals(books({documents:[bill(1,1,[pay(2,'2026-02-01',500)])],entries:[
    entry(2,'2026-02-01','Payment · bill B1 · Ann Lee',-500),entry(3,'2026-02-02','Zelle to ANN LEE',-700),entry(4,'2026-02-03','Refund from Ann Lee',700),
    entry(8,'2026-02-04','Ann Lee',-900),entry(9,'2026-02-04','Reversal of #8 · Ann Lee',900),entry(5,'2025-02-03','Ann Lee',-700),entry(6,'2026-02-03','Oak Supply',-700),entry(7,'2026-01-01','Ann Lee',-700,{opening:true})],reversals:[{id:9,entry:8}]}),2026)
  assert.deepEqual(loose.map(e => [e.id,e.cents]),[[3,700n]])
})

test('the contractor file is safe to open in a spreadsheet',() => {
  const totals = contractorTotals(books({contacts:[vendor(1,'=Ann "A" Lee')],documents:[bill(1,1,[pay(2,'2026-02-01',200005)])]}),2026)
  assert.equal(contractorCsv(2026,totals).split('\r\n')[1],`"2026","'=Ann ""A"" Lee","1 Elm St\nAustin","",2000.05,0.00,"Yes"`)
})
