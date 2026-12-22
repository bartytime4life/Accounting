const test = require('node:test')
const assert = require('node:assert/strict')
const {sortGroups} = require('../src/bank.js')

test('offers likely accounts first, without the bank itself or tracked balances', () => {
  const accounts = [['1000','Asset'],['1010','Asset'],['1100','Asset'],['2000','Liability'],['3900','Equity'],['4100','Revenue'],['6100','Expense']].map(([code,kind]) => ({code,kind}))
  const list = incoming => sortGroups(accounts,'1000',incoming).map(([kind,all]) => [kind,...all.map(a => a.code)].join(' '))
  assert.deepEqual(list(false),['Expense 6100','Asset 1010','Revenue 4100'])
  assert.equal(sortGroups(accounts,'2100',true,true)[0][0],'Asset')
  assert.deepEqual(list(true),['Revenue 4100','Asset 1010','Expense 6100'])
})
