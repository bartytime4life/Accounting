const test = require('node:test')
const assert = require('node:assert/strict')
const {firstRepeat,nextNumbers} = require('../src/repeating.js')

test('finds the first repeat date', () => {
  assert.deepEqual([['2026-01-31','month'],['2028-01-31','month'],['2026-12-15','month'],['2026-11-30','quarter'],['2028-02-29','year'],['2026-12-28','week'],['2026-02-20','2 weeks']]
    .map(([day,every]) => firstRepeat(day,every)),['2026-02-28','2028-02-29','2027-01-15','2027-02-28','2029-02-28','2027-01-04','2026-03-06'])
})

test('suggests unused invoice numbers after the newest one', () => {
  const invoices = (...numbers) => numbers.map((number,id) => ({id,number}))
  assert.deepEqual(nextNumbers(invoices('INV-0043','inv-0044','INV-0042'),2),['INV-0045','INV-0046'])
  assert.deepEqual(nextNumbers(invoices('99'),2),['100','101'])
  assert.deepEqual(nextNumbers(invoices('5','March'),2),['',''])
  assert.deepEqual(nextNumbers([],1),[''])
})
