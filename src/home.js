// What the Home page shows. Everything comes from the books already loaded.
function homeSummary(books,today) {
  const soon = new Date(Date.parse(today)+7*864e5).toISOString().slice(0,10)
  const unpaid = kind => {
    const docs = books.documents.filter(d => d.kind === kind).map(d => ({...d,balance:documentSums(d).balance})).filter(d => d.balance > 0n)
    const total = list => list.reduce((n,d) => n+d.balance,0n)
    const late = docs.filter(d => d.due < today)
    return {count:docs.length,total:total(docs),late:late.length,lateTotal:total(late),
      soon:docs.filter(d => d.due <= soon).sort((a,b) => a.due < b.due ? -1 : a.due > b.due ? 1 : a.id-b.id)}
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
if (typeof module !== 'undefined') module.exports = {homeSummary}

function createHomePanel({escapeText:esc,money,go}) {
  const {role} = document.documentElement.dataset, readOnly = role === 'accountant'
  const signed = n => n < 0n ? '−'+money(-n) : money(n)
  const many = (n,one,more=one+'s') => n+' '+(n === 1 ? one : more)
  const when = (due,today) => due < today ? `<span class="late">${many(Math.round((Date.parse(today)-Date.parse(due))/864e5),'day')} late</span>` : due === today ? 'Due today' : 'Due '+due

  return function show(view,books) {
    const now = new Date(), today = new Date(now-now.getTimezoneOffset()*60000).toISOString().slice(0,10)
    const s = homeSummary(books,today), names = new Map(books.accounts.map(a => [a.code,a.name]))
    const tile = (label,value,note,page) => `<button type="button" data-go="${page}"><span>${label}</span><b>${signed(value)}</b><small>${note}</small></button>`
    const todo = [
      ...s.waiting.map(b => [6,`${many(b.waiting,'transaction')} on ${esc(names.get(b.code))} to sort or match`,'Reconcile']),
      ...(s.repeats[0] ? [[7,`${many(s.repeats[0],'repeating invoice')} ready to post`,'Review']] : []),
      ...(s.repeats[1] ? [[8,`${many(s.repeats[1],'repeating bill')} ready to post`,'Review']] : []),
      ...(s.invoices.late ? [[7,`${many(s.invoices.late,'invoice')} overdue, ${money(s.invoices.lateTotal)} in all`,'See who owes you']] : []),
      ...(s.bills.late ? [[8,`${many(s.bills.late,'bill')} overdue, ${money(s.bills.lateTotal)} in all`,'See bills']] : []),
      ...(s.estimates ? [[7,`${many(s.estimates,'estimate')} waiting for an answer`,'See estimates']] : [])]
    const start = [['import','Bring in accounts, customers and balances from other software','Import'],['opening','Enter opening balances yourself','Opening balances'],
      [6,'Import a bank or credit card statement','Reconcile'],[7,'Make your first invoice','Invoices'],[8,'Enter a bill you need to pay','Bills']]
    const list = items => `<ul>${items.map(([to,text,label]) => `<li><span>${text}</span><button type="button" data-go="${to}">${label}</button></li>`).join('')}</ul>`
    const due = (docs,page) => docs.soon.length ? `<ul>${docs.soon.slice(0,8).map(d => `<li><span>${esc(d.party)} · ${esc(d.number)}<small>${when(d.due,today)}</small></span><b>${money(d.balance)}</b></li>`).join('')}</ul>
      ${docs.soon.length > 8 ? `<button type="button" class="link" data-go="${page}">See all ${docs.soon.length}</button>` : ''}` : '<p>Nothing due in the next 7 days.</p>'
    const accounts = rows => `<ul>${rows.map(a => `<li><span>${esc(a.name)}</span><b>${signed(a.balance)}</b></li>`).join('')}</ul>`
    const unpaid = (d,label) => d.late ? `${money(d.lateTotal)} overdue` : d.count ? `${many(d.count,label)}, none overdue` : 'All paid'
    view.innerHTML = `<div class="home">
      <div class="tiles">${tile('Cash',s.total,many(s.cash.length,'account'),5)}${tile('Customers owe you',s.invoices.total,unpaid(s.invoices,'invoice'),7)}
        ${tile('You owe vendors',s.bills.total,unpaid(s.bills,'bill'),8)}${tile('Profit this month',s.month,signed(s.year)+' this year',4)}</div>
      ${s.fresh && !readOnly ? `<section><h2>Get started</h2>${list(start)}</section>` : ''}
      ${s.fresh ? '' : `<section><h2>To do</h2>${todo.length ? list(todo) : '<p>Nothing needs you right now.</p>'}</section>
      <div class="pair"><section><h2>Money coming in</h2>${due(s.invoices,7)}</section><section><h2>Bills to pay</h2>${due(s.bills,8)}</section></div>
      <div class="pair"><section><h2>Cash</h2>${s.cash.length ? accounts(s.cash) : '<p>No cash accounts yet.</p>'}</section>
        ${s.owed.length ? `<section><h2>Cards, loans and taxes owed</h2>${accounts(s.owed)}</section>` : ''}</div>`}
      <p><small>Profit is revenue less expenses for entries dated through today. It includes invoices and bills that aren't paid yet.</small></p></div>`
    view.querySelector('.home').onclick = event => {
      const to = event.target.closest('[data-go]')?.dataset.go
      if (to) go(to)
    }
  }
}
