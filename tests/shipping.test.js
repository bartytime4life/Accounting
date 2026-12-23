const test = require('node:test')
const assert = require('node:assert/strict')
const {shipmentStatus,linesToInvoice,shippedWarnings,shipmentList} = require('../src/shipping.js')

const line = change => ({line:1,item:'B',description:'Bike',sent:4,invoiced:0,price:'45000',...change})
const shipment = change => ({id:'SHP-1',cancelled:false,date:'2027-01-05',customer:'CUS-1',party:'<b>Shop',address:'1 Road',reference:null,carrier:null,tracking:null,lines:[line({})],...change})
const money = n => '$'+Number(n)/100

test('says what is left to invoice', () => {
  const status = change => shipmentStatus(shipment(change))
  assert.deepEqual([status({}),status({lines:[line({invoiced:1})]}),status({lines:[line({invoiced:4})]}),status({cancelled:true})],
    ['To invoice','Partly invoiced','Invoiced','Cancelled'])
  assert.deepEqual(linesToInvoice(shipment({lines:[line({invoiced:1}),line({line:2,invoiced:4})]})).map(l => [l.line,l.quantity]),[[1,3]])
})

test('points out differences from the sale', () => {
  assert.deepEqual(shippedWarnings(line({}),4,45000n,money),[])
  assert.match(shippedWarnings(line({invoiced:3}),2,40000n,money).join(' '),/^Only 1 shipped.*says \$450 each/)
  assert.match(shippedWarnings(line({price:null}),1,null,money)[0],/no price/)
})

test('keeps a sale conflict visible on the shipment and while entering a price', () => {
  const warning = 'The sale names a different customer. <check>'
  const sent = shipment({lines:[line({price:null,warning})]})
  const [item] = linesToInvoice(sent)
  assert.equal(item.price,null)
  for (const price of [null,30000n]) {
    const notes = shippedWarnings(item,5,price,money)
    assert.match(notes[0],/Only 4/)
    assert.ok(notes[1].includes(warning))
    assert.doesNotMatch(notes.join(' '),/no price/)
  }
  const html = shipmentList({escapeText:s => String(s).replaceAll('<','&lt;'),table:(heads,rows) => rows,
    shared:{problems:[],shipments:[sent]},filter:'All',query:'',readOnly:true})
  assert.match(html,/different customer\. &lt;check>/)
  assert.doesNotMatch(html,/<check>|data-shipment/)
})

test('lists shipments that need attention first, and escapes names', () => {
  const list = (filter,query='',readOnly=false) => shipmentList({escapeText:s => String(s).replaceAll('<','&lt;'),table:(heads,rows) => rows,filter,query,readOnly,
    shared:{problems:['<i>'],shipments:[shipment({id:'SHP-1',lines:[line({invoiced:4})]}),shipment({id:'SHP-2'}),shipment({id:'SHP-3',cancelled:true})]}})
  assert.deepEqual([...list('All').matchAll(/<td>(SHP-\d)/g)].map(m => m[1]),['SHP-3','SHP-2','SHP-1'])
  assert.ok(!/<[bi]>/.test(list('All')))
  assert.ok(!list('Not invoiced').includes('SHP-1') && list('Not invoiced').includes('data-shipment="SHP-2"'))
  assert.ok(!list('All').includes('data-shipment="SHP-3"') && !list('All','',true).includes('data-shipment'))
  assert.match(list('All','nobody'),/No matching shipments/)
})
