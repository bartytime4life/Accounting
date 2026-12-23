const test = require('node:test')
const assert = require('node:assert/strict')
const {shipmentStatus,shipmentLineSummary,linesToInvoice,returnInvoices,shippedWarnings,shipmentList} = require('../src/shipping.js')
globalThis.dayLabel = require('../src/charts.js').dayLabel // On the page this is shared by every script.

const line = change => ({line:1,item:'B',description:'Bike',sent:4,invoiced:0,returned:0,credited:0,price:'45000',...change})
const shipment = change => {
  const s = {id:'SHP-1',cancelled:false,closed:null,late:null,returns:[],date:'2027-01-05',customer:'CUS-1',party:'<b>Shop',address:'1 Road',reference:null,carrier:null,tracking:null,lines:[line({})],...change}
  const over = s.lines.map(l => l.sent-l.returned-l.invoiced+l.credited), add = list => list.reduce((n,x) => n+Math.max(0,x),0)
  return {...s,to_invoice:add(over),to_credit:add(over.map(n => -n))}
}
const money = n => '$'+Number(n)/100

test('says what is left to invoice', () => {
  const status = change => shipmentStatus(shipment(change))
  assert.deepEqual([status({}),status({lines:[line({invoiced:1})]}),status({lines:[line({invoiced:4})]}),status({cancelled:true})],
    ['To invoice','Partly invoiced','Invoiced','Cancelled'])
  assert.deepEqual(linesToInvoice(shipment({lines:[line({invoiced:1}),line({line:2,invoiced:4})]})).map(l => [l.line,l.quantity]),[[1,3]])
})

test('the list and draft explain adjustments to the shipped quantity', () => {
  const item = line({sent:8,invoiced:4,returned:3,credited:1})
  assert.equal(shipmentLineSummary(item),'8 shipped · 4 invoiced · 3 came back · 1 credited')
  assert.equal(linesToInvoice(shipment({lines:[item]}))[0].quantity,2)
  assert.equal(shipmentLineSummary(line({})),'4 shipped · 0 invoiced')
})

test('what came back needs no invoice, or a credit', () => {
  const status = (change,more) => shipmentStatus(shipment({lines:[line(change)],...more}))
  assert.deepEqual([status({returned:4}),status({returned:1,invoiced:3}),status({returned:1,invoiced:4}),status({returned:1,invoiced:4,credited:1}),status({},{closed:'Sample'})],
    ['Returned','Invoiced','To credit','Invoiced','Closed'])
  assert.equal(linesToInvoice(shipment({lines:[line({returned:1})]}))[0].quantity,3)

  // Two invoices for one shipment line. The first was voided, and one unit of the second was credited before.
  const books = {documents:[{id:1,void_entry:9,items:[{quantity:'4'}]},{id:2,void_entry:null,items:[{quantity:'1'},{quantity:'4'}]}],
    invoice_shipments:[{document:1,item:0,shipment:'SHP-1',line:1},{document:2,item:1,shipment:'SHP-1',line:1}],
    return_credits:[{document:2,item:1,quantity:1}]}
  const back = shipment({returns:['AV-0002','AV-0003'],lines:[line({invoiced:4,returned:3,credited:1})]})
  assert.deepEqual(returnInvoices(back,books),[{document:2,items:[{item:1,quantity:2}],reason:'Returned · AV-0002, AV-0003'}])
  assert.deepEqual(returnInvoices(shipment({}),books),[])
})

test('split invoices offer only their own units up to the shared return balance', () => {
  const books={documents:[1,2,3].map(id=>({id,items:[{quantity:2}]})),
    invoice_shipments:[1,2,3].map(document=>({document,item:0,shipment:'SHP-1',line:1})),
    return_credits:[{document:1,item:0,quantity:2},{document:2,item:0,quantity:1}]}
  const s=shipment({returns:['AV-1'],lines:[line({sent:6,invoiced:6,returned:5,credited:3})]})
  assert.deepEqual(returnInvoices(s,books),[
    {document:2,items:[{item:0,quantity:1}],reason:'Returned · AV-1'},
    {document:3,items:[{item:0,quantity:2}],reason:'Returned · AV-1'}])
})

test('points out differences from the sale', () => {
  assert.deepEqual(shippedWarnings(line({}),4,45000n,money),[])
  assert.match(shippedWarnings(line({invoiced:3}),2,40000n,money).join(' '),/^Only 1 shipped.*says \$450 each/)
  assert.match(shippedWarnings(line({price:null}),1,null,money)[0],/no price/)
  assert.match(shippedWarnings(line({returned:1}),4,null,money)[0],/Only 3 left to invoice after returns/)
})

test('mixed shipments show both actions and disclose both outstanding quantities', () => {
  const mixed = shipment({lines:[line({invoiced:4,returned:1}),line({line:2,sent:3})]})
  const list = (filter,readOnly=false) => shipmentList({escapeText:String,table:(_,rows)=>rows,
    shared:{problems:[],shipments:[mixed]},filter,query:'',readOnly})
  for (const filter of ['Open','To credit','Partly invoiced']) {
    const html = list(filter)
    assert.match(html,/3 to invoice/)
    assert.match(html,/1 to credit/)
    assert.match(html,/Create invoice/)
    assert.match(html,/Credit return/)
    assert.match(html,/No invoice or credit needed/)
    assert.doesNotMatch(html,/No credit needed/)
  }
  assert.doesNotMatch(list('All',true),/<button/)
  assert.deepEqual(linesToInvoice(mixed).map(l=>[l.line,l.quantity]),[[2,3]])
})

test('a return conflict stays visible but cannot start an invoice, credit or close action', () => {
  const held = shipment({problem:'Check return AV-0002 <fixture>'})
  const html = shipmentList({escapeText:s=>String(s).replaceAll('<','&lt;'),table:(_,rows)=>rows,
    shared:{problems:[],shipments:[held]},filter:'Open',query:'',readOnly:false})
  assert.match(html,/Check return AV-0002 &lt;fixture>/)
  assert.doesNotMatch(html,/<button|<fixture>/)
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
  assert.ok(!list('Open').includes('SHP-1') && list('Open').includes('data-shipment="SHP-2"'))
  assert.ok(!list('All').includes('data-shipment="SHP-3"') && !list('All','',true).includes('data-shipment'))
  const row = change => shipmentList({escapeText:s => String(s),table:(heads,rows) => rows,filter:'All',query:'',readOnly:false,shared:{problems:[],shipments:[shipment(change)]}})
  assert.match(row({late:8}),/Shipped 8 days ago.*Create invoice.*No invoice needed/s)
  assert.match(row({lines:[line({invoiced:4,returned:1})]}),/1 came back.*Credit return.*No credit needed/s)
  assert.match(row({closed:'Sample'}),/Closed.*Sample/s)
  assert.match(list('All','nobody'),/No matching shipments/)
})
