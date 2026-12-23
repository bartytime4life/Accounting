const test = require('node:test')
const assert = require('node:assert/strict')
globalThis.itemAmount = require('../src/tax.js').itemAmount // On the page every script shares it.
const {ageBalances,ageTotals,parseCents,spreadPayment,documentSums,creditTax,pastItems,creditLimit,creditAmounts,bindCreditRow} = require('../src/billing.js')

test('return amounts ignore unrelated charges and payments, and subtract earlier credits by item', () => {
  const d={items:[{price:'45000',quantity:2},{price:'1000',quantity:1}],credits:[],balance:0n}
  const returned={items:[{item:0,quantity:1}]}
  assert.deepEqual(creditAmounts(d,returned),[45000n,0n])
  d.credits.push({items:[{item:0,cents:'70000'}]})
  assert.deepEqual(creditAmounts(d,returned),[20000n,0n])
  d.credits.push({items:[{item:0,cents:'20000'}]})
  assert.deepEqual(creditAmounts(d,returned),[0n,0n])
  assert.deepEqual(creditAmounts(d),[0n,1000n])
})

test('rechecking a return restores the unit credit, up to the remaining value', () => {
  const decimal = value => (Number(value)/100).toFixed(2)
  for (const [quantity,left,expected] of [[1,180000n,'450.00'],[2,180000n,'900.00'],[1,13000n,'130.00'],[undefined,180000n,'1800.00']]) {
    const tick = {checked:false}, box = {value:''}, values = []
    bindCreditRow({tick,box},decimal(creditLimit(left,'45000',quantity)),!!quantity,()=>values.push(box.value))
    assert.equal(tick.checked,!!quantity)
    assert.equal(box.value,quantity?expected:'')
    tick.checked=false
    tick.onchange()
    tick.checked=true
    tick.onchange()
    assert.deepEqual(values,['',expected])
    box.value='10.00'
    box.oninput()
    assert.ok(tick.checked)
    box.value=''
    box.oninput()
    assert.ok(!tick.checked)
  }
})

test('groups what is owed by how late it is', () => {
  const doc = (contact,due,balance) => ({contact,due,balance})
  // Across a leap day and a clock change, which must not shift the groups.
  const groups = ageBalances([doc(1,'2028-03-15',1n),doc(1,'2028-03-14',2n),doc(1,'2028-02-14',4n),doc(1,'2028-02-13',8n),
    doc(1,'2028-01-15',16n),doc(1,'2028-01-14',32n),doc(1,'2027-12-16',64n),doc(1,'2027-12-15',128n),doc(2,'2028-04-01',500n),doc(3,'2020-01-01',0n)],'2028-03-15')
  assert.deepEqual(groups,[{contact:2,amounts:[500n,0n,0n,0n,0n],total:500n},{contact:1,amounts:[1n,6n,24n,96n,128n],total:255n}])
  assert.deepEqual([ageTotals(groups),ageTotals([])],[[501n,6n,24n,96n,128n],[0n,0n,0n,0n,0n]])
})

test('reads typed amounts exactly', () => {
  assert.deepEqual(['10','10.5',' 0.07 ','9999999999.99'].map(parseCents),[1000n,1050n,7n,999999999999n])
  assert.deepEqual(['','1.005','-1','1,000','.5','x'].map(parseCents),Array(6).fill(null))
})

test('spreads a payment over unpaid items in order', () => {
  const docs = [{balance:3050n},{balance:0n},{balance:3050n},{balance:100n}]
  assert.deepEqual(spreadPayment(docs,4000n),[3050n,0n,950n,0n])
  assert.deepEqual(spreadPayment(docs,6200n),[3050n,0n,3050n,100n])
})

test('credits and refunds change what is paid and owed', () => {
  const doc = {total:'11999',void_entry:null,payments:[{cents:'10000'}],credits:[{cents:'5000',refund:'3001'}]}
  assert.deepEqual(documentSums(doc),{paid:6999n,credited:5000n,balance:0n})
  assert.equal(documentSums({...doc,void_entry:9}).balance,0n)
})

test('credits the same tax as the server', () => {
  const doc = {tax:'825',tax_rate:82500,items:[{taxable:1,price:'3333',quantity:3},{taxable:0,price:'2000',quantity:1}],credits:[]}
  for (const [taxable,tax] of [[5n,0n],[3333n,275n],[5000n,413n],[1661n,137n]]) {
    assert.equal(creditTax(doc,taxable),tax)
    doc.credits.push({taxable:String(taxable),tax:String(tax)})
  }
  assert.equal(creditTax({...doc,tax_rate:null},5n),0n)
})

test('past items keep the newest price and skip what no longer applies',() => {
  const doc = (id,description,price,extra={}) => ({id,kind:'invoice',items:[{description,price,code:'4100'}],...extra})
  const found = pastItems({documents:[doc(1,'Consulting','100'),doc(2,'consulting ','120'),doc(3,'Voided','5',{void_entry:9}),doc(4,'Brought forward','5',{opening:1}),
    doc(5,'Paper','5',{kind:'bill'}),doc(6,'Old','5',{items:[{description:'Old',price:'5',code:'9999'}]})]},'invoice',new Set(['4100']))
  assert.deepEqual([...found].map(([key,i]) => [key,i.price]),[['consulting','120']])
})
