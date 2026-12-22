const test = require('node:test')
const assert = require('node:assert/strict')
const {ageBalances,parseCents,spreadPayment} = require('../src/billing.js')

test('groups what is owed by how late it is', () => {
  const doc = (contact,due,balance) => ({contact,due,balance})
  // Across a leap day and a clock change, which must not shift the groups.
  const groups = ageBalances([doc(1,'2028-03-15',1n),doc(1,'2028-03-14',2n),doc(1,'2028-02-14',4n),doc(1,'2028-02-13',8n),
    doc(1,'2028-01-15',16n),doc(1,'2028-01-14',32n),doc(1,'2027-12-16',64n),doc(1,'2027-12-15',128n),doc(2,'2028-04-01',500n),doc(3,'2020-01-01',0n)],'2028-03-15')
  assert.deepEqual(groups,[{contact:2,amounts:[500n,0n,0n,0n,0n],total:500n},{contact:1,amounts:[1n,6n,24n,96n,128n],total:255n}])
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
