const test = require('node:test')
const assert = require('node:assert/strict')
const {ageBalances} = require('../src/billing.js')

test('groups what is owed by how late it is', () => {
  const doc = (contact,due,balance) => ({contact,due,balance})
  // Across a leap day and a clock change, which must not shift the groups.
  const groups = ageBalances([doc(1,'2028-03-15',1n),doc(1,'2028-03-14',2n),doc(1,'2028-02-14',4n),doc(1,'2028-02-13',8n),
    doc(1,'2028-01-15',16n),doc(1,'2028-01-14',32n),doc(1,'2027-12-16',64n),doc(1,'2027-12-15',128n),doc(2,'2028-04-01',500n),doc(3,'2020-01-01',0n)],'2028-03-15')
  assert.deepEqual(groups,[{contact:2,amounts:[500n,0n,0n,0n,0n],total:500n},{contact:1,amounts:[1n,6n,24n,96n,128n],total:255n}])
})
