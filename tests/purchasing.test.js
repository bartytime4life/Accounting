const test = require('node:test')
const assert = require('node:assert/strict')
const {orderSums,linesToBill,lineWarnings,deliveryNote,orderList} = require('../src/purchasing.js')
globalThis.dayLabel = require('../src/charts.js').dayLabel // On the page this is shared by every script.

const line = change => ({line:1,item:'W',description:'Wheel',limit:80,received:50,billed:0,price:'2500',...change})
const order = (...lines) => ({id:'PO-1001',party:'<b>Rim',due:'2027-01-25',lines})
const status = change => orderSums(order(line(change))).status
const money = n => '$'+Number(n)/100

test('says where an order stands', () => {
  assert.deepEqual(orderSums(order(line({}),line({line:2,limit:1,received:1,billed:1,price:'150'}))),
    {ordered:200150n,received:125150n,billed:150n,status:'To bill'})
  assert.deepEqual([status({billed:50}),status({billed:60}),status({received:80,billed:80}),status({billed:80}),status({received:0})],
    ['Awaiting delivery','Billed early','Billed','Billed','Awaiting delivery'])
})

test('starts a bill with what arrived, or with the rest of the order', () => {
  const lines = (...list) => linesToBill(order(...list)).map(l => [l.line,l.quantity])
  assert.deepEqual(lines(line({billed:20}),line({line:2,received:0})),[[1,30]])
  assert.deepEqual(lines(line({received:0}),line({line:2,received:0,billed:80})),[[1,80]])
  assert.deepEqual(lines(line({price:'0'})),[])
})

test('points out differences from the order', () => {
  assert.deepEqual(lineWarnings(line({}),50,2500n,money),[])
  assert.deepEqual(lineWarnings(line({}),50,null,money),[])
  assert.match(lineWarnings(line({}),51,2500n,money)[0],/^Only 50 received/)
  assert.match(lineWarnings(line({billed:50}),1,2600n,money).join(' '),/^Nothing received.*says \$25 each/)
})

test('lists orders that need a bill first, and escapes names', () => {
  const list = (filter,query='',readOnly=false) => orderList({escapeText:s => String(s).replaceAll('<','&lt;'),money,table:(heads,rows) => rows,filter,query,readOnly,
    shared:{problems:['<i>'],orders:[{...order(line({billed:80})),id:'PO-1'},{...order(line({received:0})),id:'PO-2'},{...order(line({})),id:'PO-3'}]}})
  assert.deepEqual([...list('All').matchAll(/<td>(PO-\d)/g)].map(m => m[1]),['PO-3','PO-2','PO-1'])
  assert.ok(!/<[bi]>/.test(list('All')))
  assert.ok(!list('Not billed').includes('PO-1') && list('Not billed').includes('data-order="PO-3"'))
  assert.match(list('All','po-9'),/No matching orders/)
  assert.ok(!list('All','',true).includes('data-order'))
})

test('says what a bill is waiting for', () => {
  const note = change => deliveryNote([{order:'PO-1001',description:'Wheel',quantity:30,short:20,ended:false,...change}])
  assert.equal(note({}),"20 of 30 “Wheel” haven't arrived.")
  assert.equal(note({short:1}),"1 of 30 “Wheel” hasn't arrived.")
  assert.match(note({ended:true}),/never arrived, and the order has ended/)
  assert.match(note({short:null}),/^Order PO-1001 can't be read/)
  assert.match(deliveryNote(null),/can't check/)
})
