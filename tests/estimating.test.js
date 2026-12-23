const test = require('node:test')
const assert = require('node:assert/strict')
const {estimateStatus,estimateList} = require('../src/estimating.js')
globalThis.dayLabel = require('../src/charts.js').dayLabel // On the page this is shared by every script.

test('names where an estimate stands', () => {
  const status = change => estimateStatus({document:null,declined:0,expires:'2026-01-31',...change},'2026-01-31')
  assert.deepEqual([status({}),status({expires:'2026-01-30'}),status({expires:null}),status({declined:1,expires:'2026-01-01'}),status({document:4})],
    ['Open','Expired','Open','Declined','Invoiced'])
})

test('offers only what can be done, and escapes names', () => {
  const list = (change,readOnly) => estimateList({escapeText:s => String(s).replaceAll('<','&lt;'),money:String,table:(heads,rows) => rows,today:'2026-01-01',readOnly,
    books:{documents:[{id:4,number:'77'}],estimates:[{id:1,number:'1',party:'<b>',day:'2026-01-01',expires:null,total:'5',declined:0,document:null,items:[{description:'Work'}],...change}]}})
  assert.match(list({}),/data-invoice="1".*data-revise="1".*data-decline="1"/)
  assert.ok(!list({}).includes('<b>'))
  assert.match(list({document:4}),/Invoice 77/)
  for (const html of [list({document:4}),list({},true)]) assert.ok(!/data-(invoice|revise|decline|reopen)/.test(html) && html.includes('data-estimate-pdf'))
})
