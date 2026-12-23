// The picture above each report. It shows the same figures as the rows below it.

// The same dates a year earlier. February 29 becomes the 28th.
function yearEarlier({start,end}) {
  const back = day => day.slice(0,4)-1+(day.endsWith('-02-29') ? '-02-28' : day.slice(4))
  return start && end ? {start:back(start),end:back(end)} : null
}

// How much each total changed from a year earlier, in percent, when the books go back that far.
function yearChange(books,period,report) {
  const past = yearEarlier(period)
  if (!past || !books.entries.some(e => e.day <= past.start)) return null
  const before = buildReport(books,past.start,past.end), change = (now,then) => then > 0n ? Number(now-then)/Number(then)*100 : null
  return {revenue:change(report.totals.Revenue,before.totals.Revenue),expenses:change(report.totals.Expense,before.totals.Expense),income:change(report.income,before.income)}
}

// The days something was earned or spent, in order.
function incomeDays(books,start='',end='') {
  const codes = new Set(books.accounts.filter(a => a.kind === 'Revenue' || a.kind === 'Expense').map(a => a.code))
  return books.entries.filter(e => e.day >= start && (!end || e.day <= end) && e.lines.some(l => codes.has(l.code))).map(e => e.day).sort()
}

// A period split into its months, or into years when there are more than 24 months. Each part keeps to the period.
function incomePeriods(books,{start,end}) {
  const days = incomeDays(books,start,end)
  if (!days.length) return []
  const count = () => (end.slice(0,4)-start.slice(0,4))*12+(end.slice(5,7)-start.slice(5,7))+1
  start = start || days[0]
  end = end || days.at(-1)
  if (count() > 24) [start,end] = [days[0],days.at(-1)]
  const within = (from,to) => ({start:from > start ? from : start,end:to < end ? to : end})
  if (count() > 24) return Array.from({length:end.slice(0,4)-start.slice(0,4)+1},(_,i) => {
    const year = Number(start.slice(0,4))+i, part = within(year+'-01-01',year+'-12-31'), {totals,income} = buildReport(books,part.start,part.end)
    return {...part,label:[year,''],revenue:totals.Revenue,expenses:totals.Expense,income}
  })
  const {months,rows} = monthlyIncome(books,start,end), of = label => rows.find(r => r.style !== 'item' && r.label === label).amounts
  const revenue = of('Total revenue'), expenses = of('Total expenses'), income = of('Net income')
  return months.map((m,i) => ({...within(m+'-01',monthEnd(m)),label:monthLabel(m),revenue:revenue[i],expenses:expenses[i],income:income[i]}))
}

// What to draw for a period. One month says little on its own, so it stands out among the months of the period
// it was opened from, or else among the 12 up to the newest one.
function incomeTrend(books,period,from) {
  const own = incomePeriods(books,period)
  if (own.length !== 1) return {list:own}
  const [month] = own, place = list => list.findIndex(m => m.end.slice(0,7) === month.end.slice(0,7))
  let list = from ? incomePeriods(books,from) : []
  if (place(list) < 0) {
    const days = incomeDays(books), last = days.at(-1), end = monthStart(last,11) > month.end ? month.end : last
    list = incomePeriods(books,{start:[monthStart(end,11),days[0]].sort()[1],end})
  }
  const chosen = place(list)
  if (chosen < 0 || list.length < 2) return {list:[]}
  list[chosen] = month
  return {list,chosen}
}

// What the business has, and who has a claim on it. Both sides are the same length because the books balance.
function balanceParts({accounts,totals}) {
  const sum = test => accounts.filter(a => a.kind === 'Asset' && test(a)).reduce((n,a) => n+a.amount,0n)
  const cash = sum(a => a.role === 'Cash'), owed = sum(a => a.code === '1100'), other = totals.Asset-cash-owed
  const assets = [cash,owed,other].some(n => n < 0n) ? [{name:'Assets',value:totals.Asset,color:'asset0'}]
    : [{name:'Cash',value:cash,color:'asset0'},{name:'Owed by customers',value:owed,color:'asset1'},{name:'Equipment, stock and other',value:other,color:'asset2'}]
  const short = totals.Equity < 0n
  return {has:[...assets,...(short ? [{name:'Owed beyond what the business has',value:-totals.Equity,color:'short'}] : [])],
    claims:[{name:'Liabilities',value:totals.Liability,color:'debt'},...(short ? [] : [{name:'Equity',value:totals.Equity,color:'own'}])]}
}

function cashSteps({groups,opening,closing}) {
  const steps = [...groups].map(([name,items]) => ({name:name === 'Review' ? 'To review' : name,value:items.reduce((n,i) => n+i.amount,0n),items})).filter(s => s.name !== 'To review' || s.items.length)
  return [{name:'Beginning',value:opening,total:true,color:'cash'},...steps.map(({name,value}) => ({name,value,color:value < 0n ? 'expense' : 'income'})),{name:'Ending',value:closing,total:true,color:'cash'}]
}
if (typeof module !== 'undefined') module.exports = {yearEarlier,yearChange,incomePeriods,incomeTrend,balanceParts,cashSteps}

function createPictures({money,open}) {
  const signed = n => n < 0n ? '−'+money(-n) : money(n)
  const figure = (name,n,note='') => {
    const [whole,cents] = signed(n).split('.')
    return `<div><span>${name}</span><b>${whole}<i>.${cents}</i></b>${note && `<small>${note}</small>`}</div>`
  }
  const row = (color,name,n) => `<p><i class="key ${color}"></i><b>${signed(n)}</b> ${name}</p>`
  const key = (color,name,n) => `<li><i class="key ${color}"></i>${name}${n === undefined ? '' : `<b>${signed(n)}</b>`}</li>`

  // The periods the charts were opened from, so there's a way back.
  const trail = []
  const named = p => p.preset !== 'Custom' ? p.preset.toLowerCase() : [p.start,p.end].filter(Boolean).map(dayLabel).join(' – ') || 'all dates'

  // chart is off where the columns of the table have their own.
  function income(box,books,period,report,chart=true) {
    if (trail.at(-1)?.opened !== period) trail.length = 0
    const from = trail.at(-1)?.from, {list,chosen} = chart ? incomeTrend(books,period,from) : {list:[]}
    const {totals,income} = report, change = yearChange(books,period,report)
    const than = n => change && n !== null ? `<span aria-hidden="true">${n < 0 ? '▼' : '▲'}</span> ${Math.abs(n).toFixed(1)}% ${n < 0 ? 'less' : 'more'} than a year earlier` : ''
    const margin = totals.Revenue > 0n && percentOf(income,totals.Revenue).slice(0,-1)
    box.innerHTML = `<div class="metrics">${figure('Revenue',totals.Revenue,than(change?.revenue))}${figure('Expenses',totals.Expense,than(change?.expenses))}
      ${figure(income < 0n ? 'Net loss' : 'Net income',income,than(change?.income))}${margin ? `<div><span>Net margin</span><b>${margin}<i>%</i></b><small>${income < 0n ? 'Expenses were more than revenue' : 'of revenue left after expenses'}</small></div>` : ''}</div>
      ${from || list.length > 1 || !chart ? `<div class="keys">${list.length > 1 || !chart ? `<ul class="legend">${key('income','Revenue')}${key('expense','Expenses')}${chart ? key('net','Net income') : ''}</ul>` : ''}${from ? `<button type="button" class="link back">← Back to ${named(from)}</button>` : ''}</div>` : ''}<div></div>`
    if (from) box.querySelector('.back').onclick = () => open(trail.pop().from)
    const title = i => list[i].label.join(' ').trim()
    if (list.length > 1) showChart(box.lastElementChild,{name:'Revenue, expenses and net income over time',chosen,
      draw:width => columnChart(width,{chosen,labels:list.map(m => m.label),series:[{color:'income',values:list.map(m => m.revenue)},{color:'expense',values:list.map(m => m.expenses)}],line:{color:'net',values:list.map(m => m.income)}}),
      tip:i => `<b>${title(i)}</b>${row('income','Revenue',list[i].revenue)}${row('expense','Expenses',list[i].expenses)}${row('net','Net income',list[i].income)}`,
      say:i => `${title(i)}. Revenue ${signed(list[i].revenue)}, expenses ${signed(list[i].expenses)}, net income ${signed(list[i].income)}`,
      where:title,open(i,keys) {
        const {start,end} = list[i], opened = {preset:'Custom',start,end}
        // From one month to the next, the way back stays the same.
        if (chosen === undefined) trail.push({from:period,opened})
        else if (from) trail.at(-1).opened = opened
        open(opened)
        if (keys) document.querySelector('.summary .reader')?.focus()
      }})
  }

  function balance(box,report) {
    const {has,claims} = balanceParts(report), whole = has.reduce((n,p) => n+p.value,0n)
    // Overdrawn cash or an overpaid loan can put a side below zero, and then there's nothing to divide.
    const drawn = report.totals.Asset > 0n && report.totals.Liability >= 0n
    box.innerHTML = `<div class="metrics">${figure('Assets',report.totals.Asset,'What the business has')}${figure('Liabilities',report.totals.Liability,'What it owes')}${figure('Equity',report.totals.Equity,'What is left for the owners')}</div>
      ${drawn ? `<div></div><ul class="legend">${[...has,...claims].filter(p => p.value > 0n).map(p => key(p.color,p.name,p.value)).join('')}</ul>` : ''}`
    if (drawn) showChart(box.children[1],{draw:width => shareChart(width,[{name:'Assets',parts:has},{name:'Liabilities and equity',parts:claims}],whole)})
  }

  function cash(box,flow) {
    const steps = cashSteps(flow)
    box.innerHTML = `<div class="metrics">${figure('Beginning cash',flow.opening)}${figure('Net change',flow.closing-flow.opening)}${figure('Ending cash',flow.closing)}</div><div></div>`
    showChart(box.lastElementChild,{name:'Where cash began, what moved it and where it ended',draw:width => stepChart(width,{steps}),
      tip:i => `<b>${steps[i].name}${steps[i].total ? ' cash' : ''}</b>${row(steps[i].color,steps[i].total ? 'in cash accounts' : steps[i].value < 0n ? 'went out' : 'came in',steps[i].total || steps[i].value > 0n ? steps[i].value : -steps[i].value)}`,
      say:i => `${steps[i].name}${steps[i].total ? ' cash' : ''} ${signed(steps[i].value)}`})
  }
  return {income,balance,cash}
}
