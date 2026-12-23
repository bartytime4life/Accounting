const test = require('node:test')
const assert = require('node:assert/strict')
const c = require('../src/charts.js')

const labels = n => Array.from({length:n},(_,i) => c.monthLabel(`${2025+Math.floor(i/12)}-${String(i%12+1).padStart(2,'0')}-01`))
const heights = svg => [...svg.matchAll(/V([\d.]+)Q/g)].map(m => Number(m[1]))

test('shortens amounts without changing what they say', () => {
  assert.deepEqual([0n,85049n,999949n,1000000n,4834567n,99949999n,99950000n,123456789n,-850000n,-1284900n].map(n => c.shortMoney(n)),
    ['$0','$850','$9,999','$10K','$48.3K','$999K','$1M','$1.23M','−$8,500','−$12.8K'])
  assert.deepEqual([0,250000,1000000].map(n => c.shortMoney(n,true)),['$0','$2.5K','$10K'])
  assert.deepEqual([[167n,1000n],[-4n,100n,0],[-1n,100000n],[1n,3n,0]].map(args => c.percentOf(...args)),['16.7%','−4%','0.0%','33%'])
})

test('labels an axis with round amounts that cover the figures and include zero', () => {
  assert.deepEqual(c.axisTicks(0,8632500),[0,2500000,5000000,7500000,10000000])
  assert.deepEqual(c.axisTicks(-1841139,4000000),[-2000000,0,2000000,4000000])
  assert.deepEqual(c.axisTicks(-900,-100),[-1000,-750,-500,-250,0])
  assert.deepEqual(c.axisTicks(0,0),[0,10000,20000,30000,40000])
  for (const [low,high] of [[0,1],[0,99999999999999],[-7,3],[3,5],[-123456,987654321]]) {
    const ticks = c.axisTicks(low,high)
    assert.ok(ticks.includes(0) && ticks[0] <= low && ticks.at(-1) >= high && ticks.length <= 7,`${low} to ${high}: ${ticks}`)
  }
})

test('draws columns to scale, down as well as up', () => {
  const draw = (...values) => c.columnChart(500,{labels:labels(values.length),series:[{color:'income',values}]},240)
  const {svg,at} = draw(10000n,5000n,-10000n)
  // Zero is halfway from 10 to 200. Each path turns 4 short of its end to round it.
  assert.deepEqual(heights(svg),[14,61.5,196])
  assert.ok(at.every(({x,width},i) => i === 0 || Math.abs(x-at[i-1].x-width) < 1e-9))
  assert.equal((draw(0n,0n).svg.match(/class="income"/g) || []).length,0)
})

test('fades every column but the chosen one', () => {
  const values = [100n,200n,300n], {svg} = c.columnChart(500,{labels:labels(3),series:[{color:'income',values}],chosen:1})
  assert.deepEqual([...svg.matchAll(/class="income( past)?"/g)].map(m => !!m[1]),[true,false,true])
  assert.match(svg,/<text class="mark"[^>]*>Feb</)
})

test('names as many months as fit, always with the newest', () => {
  const names = (width,n,chosen) => [...c.columnChart(width,{labels:labels(n),series:[{color:'income',values:Array(n).fill(100n)}],chosen}).svg.matchAll(/middle">(\w{3})</g)].map(m => m[1])
  assert.equal(names(900,12).length,12)
  assert.deepEqual(names(280,12),['Feb','Apr','Jun','Aug','Oct','Dec'])
  assert.ok(names(280,12,4).includes('May'))
})

test('marks the lowest and newest balance', () => {
  const days = Array.from({length:90},(_,i) => new Date(Date.UTC(2026,0,1+i)).toISOString().slice(0,10))
  const draw = values => c.balanceChart(600,{days:days.slice(0,values.length),values,color:'cash'},230).svg
  assert.match(draw(days.map((_,i) => BigInt(i === 30 ? 5000 : 900000))),/Lowest \$50<.*\$9,000</)
  // An amount that has just fallen is written under the line instead of across it.
  const height = svg => Number(svg.match(/ y="([\d.]+)" text-anchor="end">\$[\d,]+<\/text><text x/)[1])
  assert.ok(height(draw(days.map((_,i) => i < 89 ? 900000n : 400000n))) > height(draw(days.map((_,i) => i < 89 ? 100000n : 400000n))))
})

test('steps lead from the first amount to the last', () => {
  const {svg,at} = c.stepChart(700,{steps:[{name:'Beginning',value:10000n,total:true,color:'cash'},{name:'Operating',value:30000n,color:'income'},
    {name:'Financing',value:-15000n,color:'expense'},{name:'Ending',value:25000n,total:true,color:'cash'}]})
  const joins = [...svg.matchAll(/class="join" d="M[\d.]+ ([\d.]+)H/g)].map(m => Number(m[1]))
  assert.deepEqual([at.length,joins.length],[4,3])
  assert.equal(joins[2]+4,heights(svg).at(-1))
  assert.match(svg,/>\+\$300<.*>−\$150<.*>\$250</)
})

test('parts fill the whole bar, and a tiny part still shows', () => {
  const widths = svg => [...svg.matchAll(/class="age\d" x="[\d.]+%" width="([\d.]+)%"/g)].map(m => Number(m[1]))
  const all = widths(c.splitBar([{value:1n,color:'age0'},{value:0n,color:'age1'},{value:999999n,color:'age2'}]))
  assert.equal(all.length,2)
  assert.ok(all[0] > 1 && Math.abs(all[0]+all[1]-100) < 1e-9)
  const {svg} = c.shareChart(400,[{name:'Assets',parts:[{value:75n,color:'asset0'},{value:25n,color:'asset1'}]}],100n)
  assert.deepEqual([...svg.matchAll(/width="([\d.]+)"/g)].map(m => Number(m[1])),[298,100])
  assert.match(svg,/>75%<.*>25%</)
})

test('odd amounts never break a drawing', () => {
  const sizes = [0n,1n,-1n,7n,99999999999999n,-99999999999999n], drawn = []
  for (const width of [180,390,1100]) for (const n of [1,2,24,130]) for (const a of sizes) for (const b of sizes) {
    const values = Array.from({length:n},(_,i) => i%2 ? b : a), days = values.map((_,i) => new Date(Date.UTC(2026,0,1+i)).toISOString().slice(0,10))
    drawn.push(c.columnChart(width,{labels:labels(n),series:[{color:'income',values},{color:'expense',values}],line:{color:'net',values}}).svg,
      c.balanceChart(width,{days,values,color:'cash'}).svg,c.stepChart(width,{steps:values.map(value => ({name:'Step',value,color:'income'}))}).svg,
      c.sparkLine(values,'cash'),c.sparkColumns(values,'income'))
  }
  assert.ok(drawn.every(svg => !/NaN|Infinity|undefined|="-\d[^"]*" (?:height|rx)/.test(svg)))
})

test('finds months and names dates', () => {
  assert.deepEqual([c.monthStart('2026-03-31'),c.monthStart('2026-03-31',3),c.monthEnd('2028-02-10'),c.monthEnd('2026-12')],['2026-03-01','2025-12-01','2028-02-29','2026-12-31'])
  assert.deepEqual([c.dayLabel('2026-01-05'),c.monthSpan('2026-01-01','2026-12-23'),c.monthSpan('2025-07-01','2026-06-30'),c.monthSpan('2026-12-01','2026-12-23')],
    ['Jan 5, 2026','Jan – Dec 2026','Jul 2025 – Jun 2026','Dec 2026'])
})
