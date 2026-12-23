const test = require('node:test')
const assert = require('node:assert/strict')
const {buildReport,monthlyIncome,cashFlow} = require('../src/app.js')
const {monthLabel,monthStart,monthEnd} = require('../src/charts.js')
Object.assign(globalThis,{buildReport,monthlyIncome,monthLabel,monthStart,monthEnd}) // On the page these are shared by every script.
const {yearEarlier,yearChange,incomePeriods,incomeTrend,balanceParts,cashSteps} = require('../src/pictures.js')

const accounts = [['1000','Asset','Cash'],['1100','Asset','Operating'],['1500','Asset','Investing'],['2000','Liability','Operating'],['3000','Equity','Financing'],['4000','Revenue','Operating'],['6000','Expense','Operating']]
  .map(([code,kind,role]) => ({code,kind,role,name:code}))
const entry = (day,...lines) => ({id:day,day,lines:lines.map(([code,cents]) => ({code,cents:String(cents)}))})
const sale = (day,cents) => entry(day,['1000',cents],['4000',-cents]), cost = (day,cents) => entry(day,['6000',cents],['1000',-cents])
const books = (...entries) => ({accounts,entries})
const months = list => list.map(m => m.label.join(' '))
// A sale of 100 in the middle of every month from the first to the last.
const monthly = (first,count) => books(...Array.from({length:count},(_,i) => sale(monthStart(first,-i).slice(0,8)+'15',100)))

test('compares with the same dates a year earlier', () => {
  assert.deepEqual(yearEarlier({start:'2028-01-01',end:'2028-02-29'}),{start:'2027-01-01',end:'2027-02-28'})
  assert.equal(yearEarlier({start:'',end:'2026-12-31'}),null)
  const both = books(sale('2025-01-01',1000),sale('2025-03-01',1000),cost('2025-03-02',500),sale('2026-02-01',3000),cost('2026-02-02',250)), period = {start:'2026-01-01',end:'2026-12-31'}
  assert.deepEqual(Object.entries(yearChange(both,period,buildReport(both,period.start,period.end))).map(([k,n]) => k+' '+n.toFixed(1)),['revenue 50.0','expenses -50.0','income 83.3'])
  // Books that began partway through the earlier year would make this one look better than it is.
  const late = books(sale('2025-06-01',1000),sale('2026-02-01',3000))
  assert.equal(yearChange(late,period,buildReport(late,period.start,period.end)),null)
})

test('splits a period into months that add up to the report', () => {
  const b = books(entry('2025-12-31',['1000',50],['3000',-50]),sale('2026-01-10',700),sale('2026-01-20',100),cost('2026-02-05',300),sale('2026-04-01',900))
  const list = incomePeriods(b,{start:'2026-01-15',end:'2026-04-10'})
  assert.deepEqual(list.map(m => [m.start,m.end,m.revenue,m.expenses,m.income]),[['2026-01-15','2026-01-31',100n,0n,100n],['2026-02-01','2026-02-28',0n,300n,-300n],['2026-03-01','2026-03-31',0n,0n,0n],['2026-04-01','2026-04-10',900n,0n,900n]])
  assert.equal(list.reduce((n,m) => n+m.income,0n),buildReport(b,'2026-01-15','2026-04-10').income)
  // All dates begins with the first sale, not with the opening balances.
  assert.deepEqual(months(incomePeriods(b,{start:'',end:''})),['Jan 2026','Feb 2026','Mar 2026','Apr 2026'])
  assert.deepEqual(incomePeriods(b,{start:'2027-01-01',end:'2027-12-31'}),[])
})

test('splits more than 24 months into years', () => {
  assert.equal(incomePeriods(monthly('2024-01-01',24),{start:'2020-01-01',end:'2026-12-31'}).length,24)
  const list = incomePeriods(monthly('2023-07-01',30),{start:'',end:''})
  assert.deepEqual(list.map(y => [y.label[0],y.start,y.end,y.revenue]),[[2023,'2023-07-15','2023-12-31',600n],[2024,'2024-01-01','2024-12-31',1200n],[2025,'2025-01-01','2025-12-15',1200n]])
})

test('shows one month among the months around it', () => {
  const b = monthly('2025-01-01',24), trend = (start,end,from) => {
    const {list,chosen} = incomeTrend(b,{start,end},from)
    return [months(list)[0],months(list).at(-1),months(list)[chosen]]
  }
  assert.deepEqual(trend('2026-03-01','2026-03-31'),['Jan 2026','Dec 2026','Mar 2026'])
  assert.deepEqual(trend('2025-06-01','2025-06-30'),['Jan 2025','Jun 2025','Jun 2025']) // The books begin in January.
  assert.deepEqual(trend('2025-06-01','2025-06-30',{start:'2025-04-01',end:'2025-09-30'}),['Apr 2025','Sep 2025','Jun 2025'])
  assert.deepEqual(trend('2026-03-01','2026-03-31',{start:'2025-04-01',end:'2025-09-30'}),['Jan 2026','Dec 2026','Mar 2026'])
  // The chosen month has the report's own figures, even for part of it.
  const {list,chosen} = incomeTrend(b,{start:'2026-03-01',end:'2026-03-10'})
  assert.deepEqual([list,chosen],[[],undefined])
  const part = incomeTrend(books(sale('2026-02-01',5),sale('2026-03-02',70),sale('2026-03-20',30)),{start:'2026-03-01',end:'2026-03-10'})
  assert.deepEqual([part.list.map(m => m.revenue),part.chosen],[[5n,70n],1])
  assert.equal(incomeTrend(b,{start:'2026-01-01',end:'2026-12-31'}).chosen,undefined)
  assert.deepEqual(incomeTrend(books(sale('2026-03-02',70)),{start:'2026-03-01',end:'2026-03-31'}),{list:[]})
})

test('both sides of the balance sheet come out the same length', () => {
  const parts = (...lines) => {
    const {has,claims} = balanceParts(buildReport(books(entry('2026-01-01',...lines)))), sum = list => list.reduce((n,p) => n+p.value,0n)
    assert.equal(sum(has),sum(claims))
    return [has.map(p => p.value),claims.map(p => p.value)]
  }
  assert.deepEqual(parts(['1000',500],['1100',300],['1500',200],['2000',-400],['3000',-600]),[[500n,300n,200n],[400n,600n]])
  assert.deepEqual(parts(['1000',100],['2000',-400],['3000',300]),[[100n,0n,0n,300n],[400n]]) // It owes more than it has.
  assert.deepEqual(parts(['1000',-100],['1100',300],['3000',-200]),[[200n],[0n,200n]]) // One overdrawn account can't be a piece of a bar.
})

test('steps from the cash at the start to the cash at the end', () => {
  const b = books(sale('2025-12-01',1000),sale('2026-01-05',700),cost('2026-01-06',200),entry('2026-01-07',['1500',400],['1000',-400]))
  const steps = cashSteps(cashFlow(b,'2026-01-01','2026-01-31'))
  assert.deepEqual(steps.map(s => [s.name,s.value]),[['Beginning',1000n],['Operating',500n],['Investing',-400n],['Financing',0n],['Ending',1100n]])
  assert.equal(steps.slice(0,-1).reduce((n,s) => n+s.value,0n),steps.at(-1).value)
})

test('account names matching report totals do not change the income chart', () => {
  const b = books(sale('2026-02-01',700),cost('2026-02-02',300))
  b.accounts = accounts.map(a => a.code === '4000' ? {...a,name:'Total expenses'} : a)
  const [month] = incomePeriods(b,{start:'2026-02-01',end:'2026-02-28'})
  assert.equal(month.expenses,300n)
})
