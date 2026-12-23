const test = require('node:test')
const assert = require('node:assert/strict')
const {budgetUse,budgetPace} = require('../src/budgets.js')

const accounts = [{code:'1000',name:'Checking',kind:'Asset'},{code:'1200',name:'Inventory',kind:'Asset'},{code:'5000',name:'Cost of goods sold',kind:'Expense'}]
const entry = (id,day,code,cents,more={}) => ({id,day,lines:[{code,cents:String(cents)},{code:'1000',cents:String(-cents)}],...more})
const budget = (code,cents,start='2026-01-01',end='2026-12-31') => ({id:1,code,start,end,cents:String(cents),shared:0})
const books = (budgets,entries,more={}) => ({accounts,budgets,entries,reversals:[],documents:[],...more})
const use = (...args) => budgetUse(books(...args)).map(({used,left,percent}) => [used,left,percent])

test('counts the account within its period, including both end dates',() => {
  const entries = [entry(1,'2025-12-31','5000',900),entry(2,'2026-01-01','5000',3000),entry(3,'2026-12-31','5000',1500),entry(4,'2027-01-01','5000',900),entry(5,'2026-05-01','1200',700)]
  assert.deepEqual(use([budget('5000',10000)],entries),[[4500n,5500n,45]])
  assert.deepEqual(use([budget('5000',4000)],entries),[[4500n,-500n,112]])
  assert.deepEqual(use([budget('5000',4000)],[]),[[0n,4000n,0]])
})

test('credits and expenses entered with opening balances count',() => {
  assert.deepEqual(use([budget('5000',10000)],[entry(1,'2026-03-31','5000',2000,{opening:true}),entry(2,'2026-04-02','5000',-500)]),[[1500n,8500n,15]])
})

test('an asset counts what was bought, not opening stock or stock used',() => {
  const entries = [entry(1,'2026-01-01','1200',9000,{opening:true}),entry(2,'2026-02-01','1200',5000),entry(3,'2026-02-02','1200',-4000),entry(4,'2026-02-03','1200',-1000),entry(5,'2026-02-04','1200',-500)]
  const more = {documents:[{void_entry:null,credits:[{id:4}]}],reversals:[{id:5,entry:2}]}
  assert.deepEqual(use([budget('1200',10000)],entries,more),[[3500n,6500n,35]])
})

test('compares what is used with how much of the period has gone',() => {
  const pace = (percent,today,left=1n) => budgetPace({start:'2026-01-01',end:'2026-12-31',percent,left},today)
  assert.deepEqual([pace(0,'2026-12-31'),pace(50,'2026-07-02').state,pace(55,'2026-07-02').state,pace(56,'2026-07-02').state],[{gone:100,state:'good'},'good','good','high'])
  assert.deepEqual([pace(0,'2025-12-31'),pace(101,'2026-07-02',-1n).state,pace(100,'2027-05-01',0n)],[{gone:0,state:'soon'},'over',{gone:100,state:'good'}])
})
