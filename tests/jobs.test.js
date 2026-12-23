const test = require('node:test')
const assert = require('node:assert/strict')
const {entryJobs,jobTotals} = require('../src/jobs.js')
const {jobIncome,monthlyIncome} = require('../src/app.js')

const entry = (id,code,cents,day='2026-01-05') => ({id,day,memo:'E'+id,lines:[{code,cents:String(cents)},{code:'1000',cents:String(-cents)}]})
const books = {accounts:[['1000','Asset'],['4100','Revenue'],['6000','Expense']].map(([code,kind]) => ({code,kind,name:code})),
  jobs:[{id:1,name:'Kitchen'},{id:2,name:'Deck'},{id:3,name:'Unused'}],entry_jobs:[{entry:1,job:1},{entry:2,job:1},{entry:4,job:2},{entry:6,job:2}],reversals:[{id:7,entry:6}],
  documents:[{id:1,void_entry:null,credits:[{id:3}]},{id:4,void_entry:5,credits:[]}],
  entries:[entry(1,'4100',-10000),entry(2,'6000',3000),entry(3,'4100',1000),entry(4,'4100',-500),entry(5,'4100',500),entry(6,'6000',70),entry(7,'6000',-70),entry(8,'6000',900),entry(9,'4100',-1,'2027-01-01')]}

test('corrections follow the entry they correct',() => {
  assert.deepEqual([...entryJobs(books)].sort((a,b) => a[0]-b[0]),[[1,1],[2,1],[3,1],[4,2],[5,2],[6,2],[7,2]])
  assert.deepEqual(jobTotals(books).map(j => [j.name,j.income,j.costs,j.profit]),[['Kitchen',9000n,3000n,6000n],['Deck',0n,0n,0n],['Unused',0n,0n,0n]])
})

test('income by job adds up to the income statement',() => {
  const {jobs,rows} = jobIncome(books,'2026-01-01','2026-12-31',entryJobs(books)), net = rows.at(-1).amounts
  assert.deepEqual(jobs,['Kitchen','Deck'])
  assert.deepEqual(net,[6000n,0n,-900n,5100n])
  assert.equal(net.at(-1),monthlyIncome(books,'2026-01-01','2026-12-31').rows.at(-1).amounts.at(-1))
})
