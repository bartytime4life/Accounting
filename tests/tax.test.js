const test = require('node:test')
const assert = require('node:assert/strict')
const {taxAmount,taxReport,taxRows,itemAmount,itemQuantity,parseQuantity} = require('../src/tax.js')

const invoice = (day,extra={}) => ({kind:'invoice',day,void_day:null,opening:0,tax:'82',tax_name:'City',tax_rate:82500,credits:[],
  items:[{taxable:1,price:'333',quantity:3},{taxable:0,price:'500',quantity:1}],...extra})

test('rounds the same way as the server', () => {
  for (const [base,rate,expected] of [[999n,82500,82n],[1000n,82500,83n],[100n,45000,5n],[100n,44999,4n],[1n,1,0n]])
    assert.equal(taxAmount(base,rate),expected)
})

test('groups invoices by rate within the dates', () => {
  const documents = [invoice('2026-01-05'),invoice('2026-02-01'),invoice('2026-01-31',{tax:'0',tax_rate:null,tax_name:null,
    items:[{taxable:0,price:'1000',quantity:1}]}),invoice('2026-01-31',{opening:1}),invoice('2026-01-09',{kind:'bill'})]
  const groups = taxReport({documents},'2026-01-01','2026-01-31')
  assert.deepEqual(groups.map(g => [g.label,g.taxable,g.other,g.tax]),
    [['City · 8.25%',999n,500n,82n],['No sales tax charged',0n,1000n,0n]])
  const rows = taxRows(groups)
  assert.equal(rows.at(-1).amount,82n)
  assert.equal(rows.at(-2).amount,2499n)
})

test('a void reduces the period it happens in', () => {
  const books = {documents:[invoice('2026-01-05',{void_day:'2026-02-03'})]}
  assert.equal(taxReport(books,'2026-01-01','2026-01-31')[0].tax,82n)
  assert.equal(taxReport(books,'2026-02-01','2026-02-28')[0].tax,-82n)
  assert.equal(taxReport(books)[0].tax,0n)
})

test('a credit reduces the period it happens in', () => {
  const books = {documents:[invoice('2026-01-05',{credits:[{day:'2026-02-03',cents:'641',tax:'41',taxable:'500'}]})]}
  assert.equal(taxReport(books,'2026-01-01','2026-01-31')[0].tax,82n)
  const [group] = taxReport(books,'2026-02-01','2026-02-28')
  assert.deepEqual([group.taxable,group.other,group.tax],[-500n,-100n,-41n])
})

test('quantities can have two decimal places',() => {
  assert.deepEqual(['3','1.50','0.25','12.05'].map(parseQuantity).map(q => [q.quantity,q.per,itemQuantity(q)]),[[3,1,'3'],[150,100,'1.5'],[25,100,'0.25'],[1205,100,'12.05']])
  assert.deepEqual(['','0','0.00','1.234','-1','1e3','.5','1234567'].map(parseQuantity),Array(8).fill(null))
  assert.deepEqual([[15,10,'8550'],[25,100,'333'],[1,1,'7'],[5,10,'1']].map(([quantity,per,price]) => itemAmount({quantity,per,price})),[12825n,83n,7n,1n])
})
