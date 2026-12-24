// What each budget has used: everything posted to the account in its period, less voids, credits and reversals.
// An asset counts only what was bought. Its opening balance came earlier, and stock used later isn't money back.
function budgetUse(books) {
  const accounts = new Map(books.accounts.map(a => [a.code,a]))
  const corrections = new Set([...books.reversals.map(r => r.id),...books.documents.flatMap(d => [d.void_entry,...d.credits.map(c => c.id)])])
  return books.budgets.map(b => {
    const {name,kind} = accounts.get(b.code)
    let used = 0n
    for (const e of books.entries) if (e.day >= b.start && e.day <= b.end)
      for (const l of e.lines) if (l.code === b.code && (kind === 'Expense' || !e.opening && (BigInt(l.cents) > 0n || corrections.has(e.id)))) used += BigInt(l.cents)
    const total = BigInt(b.cents)
    return {...b,name,total,used,left:total-used,percent:used > 0n ? Number(used*100n/total) : 0}
  })
}

// How much of the period has gone, and whether spending is keeping to it. Up to 5 points ahead still counts as on track.
function budgetPace({start,end,percent,left},today) {
  const day = d => Date.parse(d)/864e5, gone = Math.min(100,Math.max(0,(day(today)-day(start)+1)/(day(end)-day(start)+1)*100))
  return {gone,state:left < 0n ? 'over' : today < start ? 'soon' : percent > gone+5 ? 'high' : 'good'}
}
if (typeof module !== 'undefined') module.exports = {budgetUse,budgetPace}

function createBudgetsPanel({escapeText:esc,money,decimal,table,load}) {
  const dialog = document.querySelector('#billingDialog'), {role,orders} = document.documentElement.dataset
  const readOnly = role === 'accountant', signed = n => n < 0n ? '−'+money(-n) : money(n)

  async function send(data) {
    dialog.inert = true
    try {
      const response = await fetch('budgets',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
      if (!response.ok) throw Error(await response.json())
      dialog.close()
      await load()
    } catch (error) {
      dialog.querySelector('[role=alert]').textContent = error instanceof TypeError ? 'Save unconfirmed. Reload and check before retrying.' : error.message
    } finally { dialog.inert = false }
  }

  function edit(books,b) {
    const year = new Date().getFullYear()
    const accounts = books.accounts.filter(a => a.kind === 'Expense' || a.kind === 'Asset' && a.role !== 'Cash' && a.code !== '1100')
    dialog.innerHTML = `<div class="bar"><h2>${b ? 'Change budget' : 'New budget'}</h2><button type="button" id="shut" aria-label="Close">×</button></div>
      <form><label>Account<select name="code" required><option value="">Choose account</option>${accounts.map(a =>
        `<option value="${a.code}" ${a.code === b?.code ? 'selected' : ''}>${a.code} · ${esc(a.name)}</option>`).join('')}</select></label>
      <label>From<input type="date" name="start" required max="9999-12-31" value="${b?.start ?? year+'-01-01'}"></label>
      <label>Through<input type="date" name="end" required max="9999-12-31" value="${b?.end ?? year+'-12-31'}"></label>
      <label>Amount<input name="amount" required inputmode="decimal" maxlength="13" placeholder="0.00" value="${b ? decimal(b.total) : ''}"></label>
      ${orders ? `<label class="tick"><input type="checkbox" name="shared" ${b?.shared ? 'checked' : ''}>Share with Production Demand Desk and the other apps</label>
        <p><small>Puts the account, dates and amount in the shared folder. What was spent is not shared.</small></p>` : ''}
      <p role="alert"></p><footer><button class="primary">Save budget</button>${b ? ' <button type="button" id="removeBudget">Remove</button>' : ''}</footer></form>`
    dialog.onclick = null
    dialog.querySelector('#shut').onclick = () => dialog.close()
    if (!dialog.open) dialog.showModal()
    dialog.querySelector('form').onsubmit = event => {
      event.preventDefault()
      const {code,start,end,amount,shared} = Object.fromEntries(new FormData(event.target))
      send({id:b?.id ?? null,code,start,end,amount:amount.trim(),shared:orders ? !!shared : !!b?.shared})
    }
    if (b) dialog.querySelector('#removeBudget').onclick = () => {
      if (confirm('Remove this budget? The entries in the account stay.')) send({id:b.id,remove:true})
    }
  }

  return (view,books) => {
    const budgets = budgetUse(books), now = new Date(), today = new Date(now-now.getTimezoneOffset()*60000).toISOString().slice(0,10)
    const dates = b => b.start.slice(0,4) === b.end.slice(0,4) ? dayLabel(b.start).split(',')[0]+' – '+dayLabel(b.end) : dayLabel(b.start)+' – '+dayLabel(b.end)
    const progress = b => {
      const {gone,state} = budgetPace(b,today), words = {over:'! Over budget',high:'▲ Running high',good:'✓ On track',soon:'Starts '+dayLabel(b.start)}
      return meterBar(b.percent,state,state === 'soon' ? null : gone)+`<small>${b.percent}% used · <b class="${state}">${words[state]}</b></small>`
    }
    const rows = budgets.map(b => `<tr><td>${readOnly ? '' : `<button class="link" data-budget="${b.id}">`}${b.code} · ${esc(b.name)}${readOnly ? '' : '</button>'}<small>${dates(b)}${b.shared && orders ? '<br>Shared with the other apps' : ''}</small></td>
      <td>${progress(b)}</td><td data-label="Budget">${money(b.total)}</td><td data-label="Used">${signed(b.used)}</td>
      <td class="main"${b.left < 0n ? '' : ' data-label="Left"'}>${b.left < 0n ? `<b class="warning">${money(-b.left)} over</b>` : money(b.left)}</td></tr>`).join('')
    view.innerHTML = `<div class="contacts budgets">${readOnly ? '' : '<div class="billTop"><div class="actions"><button class="primary" id="newBudget">+ New budget</button></div></div>'}
      ${rows ? table(['Account','Progress','Budget','Used','Left'],rows,'cards') : '<p class="empty">No budgets yet. Add one to see how much of it is used.</p>'}
      <p class="flowNote">${rows ? 'The line on each bar marks how much of the period has gone. ' : ''}Used is everything posted to the account in the period, including bills that aren't paid yet. Going over a budget is shown here but never blocks an entry.</p></div>`
    if (readOnly) return
    view.querySelector('#newBudget').onclick = () => edit(books)
    for (const button of view.querySelectorAll('[data-budget]')) button.onclick = () => edit(books,budgets.find(b => b.id === Number(button.dataset.budget)))
  }
}
