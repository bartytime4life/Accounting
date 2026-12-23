// What the Home page shows. Everything comes from the books already loaded.
function homeSummary(books,today) {
  const unpaid = kind => {
    const docs = books.documents.filter(d => d.kind === kind).map(d => ({...d,balance:documentSums(d).balance})).filter(d => d.balance > 0n)
    const total = list => list.reduce((n,d) => n+d.balance,0n)
    const late = docs.filter(d => d.due < today)
    docs.sort((a,b) => a.due < b.due ? -1 : a.due > b.due ? 1 : a.id-b.id)
    return {docs,count:docs.length,total:total(docs),late:late.length,lateTotal:total(late)}
  }
  const profit = start => buildReport(books,start,today).income
  // Money in the bank today. An entry dated later hasn't happened yet.
  const now = new Map(buildReport(books,'',today).accounts.map(a => [a.code,a.balance]))
  const cash = books.accounts.filter(a => a.role === 'Cash').map(a => ({code:a.code,name:a.name,balance:now.get(a.code)}))
  const owed = books.accounts.filter(a => a.kind === 'Liability' && a.code !== '2000' && now.get(a.code)).map(a => ({code:a.code,name:a.name,balance:-now.get(a.code)}))
  return {cash,owed,total:cash.reduce((n,a) => n+a.balance,0n),invoices:unpaid('invoice'),bills:unpaid('bill'),
    month:profit(today.slice(0,8)+'01'),year:profit(today.slice(0,5)+'01-01'),
    repeats:['invoice','bill'].map(kind => books.repeats.filter(r => r.kind === kind && r.next <= today).length),
    waiting:books.bank.filter(b => b.waiting),
    estimates:books.estimates.filter(e => !e.document && !e.declined && !(e.expires && e.expires < today)).length,
    fresh:!books.entries.length}
}

// Cash at the end of each day, with what was there before the first one.
function cashDays(books,start,end) {
  const cash = new Set(books.accounts.filter(a => a.role === 'Cash').map(a => a.code)), moved = new Map(), days = []
  let balance = 0n
  for (const e of books.entries) if (e.day <= end) for (const l of e.lines) if (cash.has(l.code)) {
    if (e.day < start) balance += BigInt(l.cents)
    else moved.set(e.day,(moved.get(e.day) ?? 0n)+BigInt(l.cents))
  }
  for (let time = Date.parse(start); time <= Date.parse(end); time += 864e5) {
    const day = new Date(time).toISOString().slice(0,10)
    days.push({day,balance:balance += moved.get(day) ?? 0n})
  }
  return days
}

// What the charts on the Home page show: the last 12 months, or fewer for new books, but always at least 6.
function homeTrends(books,today) {
  const first = monthStart(books.entries.reduce((day,e) => e.day < day ? e.day : day,today))
  const start = [monthStart(today,11),first,monthStart(today,5)].sort()[1]
  const {months,rows} = monthlyIncome(books,start,today), total = label => rows.find(r => r.style !== 'item' && r.label === label).amounts
  // The cash line starts the day before cash first moved, so a new business isn't shown months of nothing.
  const cash = cashDays(books,start,today), moved = cash.findIndex(c => c.balance)
  const spent = buildReport(books,start,today).accounts.filter(a => a.kind === 'Expense' && a.amount > 0n).sort((a,b) => a.amount < b.amount ? 1 : a.amount > b.amount ? -1 : 0)
  return {start,months,income:total('Total revenue'),expenses:total('Total expenses'),profit:total('Net income'),cash:cash.slice(Math.max(0,moved-1)),
    spent:spent.slice(0,7),rest:spent.slice(7).reduce((n,a) => n+a.amount,0n)}
}
if (typeof module !== 'undefined') module.exports = {homeSummary,homeTrends,cashDays}

function createHomePanel({escapeText:esc,money,go}) {
  const {role} = document.documentElement.dataset, readOnly = role === 'accountant'
  const signed = n => n < 0n ? '−'+money(-n) : money(n)
  const many = (n,one,more=one+'s') => n+' '+(n === 1 ? one : more)
  const when = (due,today) => due < today ? `<span class="late">${many(Math.round((Date.parse(today)-Date.parse(due))/864e5),'day')} late</span>` : due === today ? 'Due today' : 'Due '+dayLabel(due)
  const card = (place,title,body,span='',more='') => `<section class="${place}"><div class="cardTop"><h2>${title}</h2>${span && `<small>${span}</small>`}${more}</div>${body}</section>`
  const list = items => `<ul>${items.map(([text,amount]) => `<li><span>${text}</span><b>${amount}</b></li>`).join('')}</ul>`
  const tasks = items => `<ul class="tasks">${items.map(([place,count,text,label,late]) => `<li><button type="button" data-go="${place}"><b${late ? ' class="late"' : ''}>${count}</b> <span>${text}<small>${label}</small></span></button></li>`).join('')}</ul>`
  const key = (color,name,value) => `<li><i class="key ${color}"></i><span>${name}</span><b>${value}</b></li>`

  return function show(view,books) {
    const now = new Date(), today = new Date(now-now.getTimezoneOffset()*60000).toISOString().slice(0,10)
    const s = homeSummary(books,today), names = new Map(books.accounts.map(a => [a.code,a.name]))
    const t = s.fresh ? null : homeTrends(books,today)
    const places = [], to = (...place) => places.push(place)-1 // What each button opens.
    const tile = (label,value,note,place,picture) => {
      const [whole,cents] = signed(value).split('.')
      return `<button type="button" data-go="${place}"><span>${label}</span><b${whole.length > 10 ? ' class="long"' : ''}>${whole}<i>.${cents}</i></b><small>${note}</small>${picture}</button>`
    }
    const todo = [
      ...s.waiting.map(b => [to(6),b.waiting,`${b.waiting === 1 ? 'transaction' : 'transactions'} on ${esc(names.get(b.code))} to sort or match`,'Reconcile']),
      ...(s.repeats[0] ? [[to(7),s.repeats[0],`repeating ${s.repeats[0] === 1 ? 'invoice' : 'invoices'} ready to post`,'Review']] : []),
      ...(s.repeats[1] ? [[to(8),s.repeats[1],`repeating ${s.repeats[1] === 1 ? 'bill' : 'bills'} ready to post`,'Review']] : []),
      ...(s.invoices.late ? [[to(7,{view:1}),s.invoices.late,`${s.invoices.late === 1 ? 'invoice' : 'invoices'} overdue, ${money(s.invoices.lateTotal)} in all`,'See who owes you',true]] : []),
      ...(s.bills.late ? [[to(8,{view:0,filter:'Overdue'}),s.bills.late,`${s.bills.late === 1 ? 'bill' : 'bills'} overdue, ${money(s.bills.lateTotal)} in all`,'See bills',true]] : []),
      ...(s.estimates ? [[to(7,{view:2}),s.estimates,`${s.estimates === 1 ? 'estimate' : 'estimates'} waiting for an answer`,'See estimates']] : [])]
    const start = [['import','Bring in accounts, customers and balances from other software','Import'],['opening','Enter opening balances yourself','Opening balances'],
      [6,'Import a bank or credit card statement','Reconcile'],[7,'Make your first invoice','Invoices'],[8,'Enter a bill you need to pay','Bills']]
    const none = kind => books.documents.some(d => d.kind === kind) ? 'All paid' : `No ${kind}s yet`
    const unpaid = (d,kind) => d.late ? `${money(d.lateTotal)} overdue` : d.count ? `${many(d.count,kind)}, none overdue` : none(kind)
    const owed = ({docs}) => ageTotals(ageBalances(docs,today)), bar = d => d.count ? ageBar(owed(d)) : ''
    const link = (place,text) => `<button type="button" class="link" data-go="${place}">${text}</button>`
    const due = (d,kind,page,{docs}=d) => docs.length ? bar(d)+ageLegend(owed(d),ages.map(([label]) => label),money)
      + list(docs.slice(0,4).map(d => [`${link(to(page,{view:0,detail:d.id}),`${esc(d.party)} · <span class="whole">${esc(d.number)}</span>`)}<small>${when(d.due,today)}</small>`,money(d.balance)]))
      + (docs.length > 4 ? link(to(page,{view:0,filter:'Unpaid'}),`See all ${docs.length}`) : '') : `<p>${none(kind)}.</p>`
    const balances = rows => list(rows.map(a => [`<button type="button" class="link" data-code="${a.code}">${esc(a.name)}</button>`,signed(a.balance)]))
    const before = t?.cash.findLast(c => c.day < monthStart(today)), moved = before && s.total-before.balance
    const months = t?.months.map(monthLabel), year = t && monthSpan(t.start,today)
    view.innerHTML = `<div class="home">
      <div class="tiles">${tile('Cash',s.total,moved ? `${moved > 0n ? 'Up' : 'Down'} ${money(moved < 0n ? -moved : moved)} this month` : many(s.cash.length,'account'),to(5,{period:'Month to date'}),t ? sparkLine(t.cash.filter((_,i) => (t.cash.length-1-i)%7 === 0).map(c => c.balance),'cash') : '')}
        ${tile('Customers owe you',s.invoices.total,unpaid(s.invoices,'invoice'),to(7,{view:1}),bar(s.invoices))}${tile('You owe vendors',s.bills.total,unpaid(s.bills,'bill'),to(8,{view:1}),bar(s.bills))}
        ${tile('Profit this month',s.month,signed(s.year)+' this year',to(4,{period:'Month to date',columns:''}),t ? sparkColumns(t.profit.slice(0,-1),'income') : '')}</div>
      <div class="board">${s.fresh ? readOnly ? '' : card('full','Get started',tasks(start.map(([page,...rest],i) => [to(page),i+1,...rest]))) : `
      ${card('side','To do',todo.length ? tasks(todo) : '<p>Nothing needs you right now.</p>')}
      ${card('wide','Income and expenses',`<ul class="legend">${key('income','Income',signed(t.income.at(-1)))}${key('expense','Expenses',signed(t.expenses.at(-1)))}${key('net','Profit',signed(t.profit.at(-1)))}</ul>${t.months.length ? '<div id="homeIncome"></div>' : '<p>Nothing earned or spent in these months.</p>'}`,year,link(to(4,{period:{start:t.start,end:today},columns:'months'}),'Income statement'))}
      ${card('wide','Cash over time','<div id="homeCash"></div>',monthSpan(t.cash[0].day,today),link(to(5,{period:{start:t.cash[0].day,end:today}}),'Cash flow'))}
      ${card('side','Cash accounts',(s.cash.length ? balances(s.cash) : '<p>No cash accounts yet.</p>')+(s.owed.length ? '<h2>Cards, loans and taxes owed</h2>'+balances(s.owed) : ''))}
      ${card('third','Where the money went',t.spent.length ? rankBars([...t.spent.map(a => ({name:esc(a.name),value:a.amount})),...(t.rest ? [{name:'Everything else',value:t.rest}] : [])].map(r => ({...r,note:money(r.value)})),'expense') : '<p>No expenses yet.</p>',year)}
      ${card('third','Money coming in',due(s.invoices,'invoice',7))}
      ${card('third','Bills to pay',due(s.bills,'bill',8))}`}</div>
      <p><small>Profit is revenue less expenses for entries dated through today. It includes invoices and bills that aren't paid yet.</small></p></div>`
    if (t) {
      const days = t.cash.map(c => c.day)
      const row = (color,name,n) => `<p><i class="key ${color}"></i><b>${signed(n)}</b> ${name}</p>`
      const month = day => ({start:monthStart(day),end:monthEnd(day) < today ? monthEnd(day) : today})
      if (months.length) showChart(view.querySelector('#homeIncome'),{name:'Income and expenses by month',fill:true,
        draw:(width,height) => columnChart(width,{labels:months,series:[{color:'income',values:t.income.slice(0,-1)},{color:'expense',values:t.expenses.slice(0,-1)}],line:{color:'net',values:t.profit.slice(0,-1)}},height),
        tip:i => `<b>${months[i].join(' ')}</b>${row('income','Income',t.income[i])}${row('expense','Expenses',t.expenses[i])}${row('net','Profit',t.profit[i])}`,
        say:i => `${months[i].join(' ')}. Income ${signed(t.income[i])}, expenses ${signed(t.expenses[i])}, profit ${signed(t.profit[i])}`,
        where:i => months[i].join(' '),open:i => go(4,{period:month(t.months[i]),columns:''})})
      showChart(view.querySelector('#homeCash'),{name:'Cash at the end of each day',jump:7,fill:true,
        draw:(width,height) => balanceChart(width,{color:'cash',days,values:t.cash.map(c => c.balance)},height),
        tip:i => `<b>${dayLabel(days[i])}</b>${row('cash','Cash',t.cash[i].balance)}`,say:i => `${dayLabel(days[i])}. Cash ${signed(t.cash[i].balance)}`,
        where:i => `cash flow for ${monthLabel(days[i]).join(' ')}`,open:i => go(5,{period:month(days[i])})})
    }
    view.querySelector('.home').onclick = event => {
      const place = places[event.target.closest('[data-go]')?.dataset.go]
      if (place) go(...place)
    }
  }
}
