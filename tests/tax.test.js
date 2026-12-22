const test = require('node:test')
const assert = require('node:assert/strict')
const {taxAmount,taxReport,taxRows} = require('../src/tax.js')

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
