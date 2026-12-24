function createOpeningPanel({escapeText:esc,money,decimal,load,getBooks}) {
  const dialog = document.querySelector('#openingDialog')
  const find = selector => dialog.querySelector(selector)
  const valid = raw => /^\d{1,10}(\.\d{1,2})?$/.test(raw)
  const cents = raw => {
    const [a,b=''] = raw.split('.')
    return BigInt(a+b.padEnd(2,'0'))
  }
  const groups = {Asset:'What the business owns',Liability:'What it owes',Equity:'Equity',
    Revenue:'Income so far this year',Expense:'Expenses so far this year'}

  function frame(title,body) {
    dialog.innerHTML = `<div class="bar"><h2>${title}</h2><button type="button" id="closeOpening" aria-label="Close">×</button></div>
      <form id="openingForm">${body}<p role="alert" id="openingError"></p></form>`
    find('#closeOpening').onclick = () => dialog.close()
    if (!dialog.open) dialog.showModal()
    dialog.scrollTop = 0
  }

  async function send(data) {
    const button = find('.primary')
    button.disabled = dialog.inert = true
    try {
      const response = await fetch('opening',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
      if (!response.ok) throw Error(await response.json())
      dialog.close()
      await load()
    } catch (error) {
      find('#openingError').textContent = error instanceof TypeError ? 'Save unconfirmed. Reload and check before retrying.' : error.message
      find('#openingError').scrollIntoView({block:'nearest'})
    } finally { button.disabled = dialog.inert = false }
  }

  function entered({day,entries}) {
    frame('Opening balances',`<p>Entered as of <b>${dayLabel(day)}</b> in ${entries} journal ${entries === 1 ? 'entry' : 'entries'}. See them in the Journal.</p>
      <p>You can undo them to make a correction until a payment or bank reconciliation uses them.</p>
      <footer><button class="primary">Undo opening balances</button></footer>`)
    find('form').onsubmit = event => {
      event.preventDefault()
      if (confirm('Remove the opening balances and the unpaid invoices and bills entered with them?')) send({undo:true})
    }
  }

  // filled: {source, date, lines: {code: cents}, documents} from an import, still to be checked.
  function enter(filled) {
    const books = getBooks(), token = crypto.randomUUID(), now = new Date()
    const lastYearEnd = now.getFullYear()-1+'-12-31'
    const accounts = books.accounts.filter(a => !['1100','2000','3900'].includes(a.code))
    const equity = accounts.filter(a => a.kind === 'Equity')
    frame('Opening balances',`<p>${filled ? `Filled in from ${esc(filled.source)}. Compare it with that system's own trial balance before posting.`
        : "Copy the balances from your old system's trial balance. Leave blank anything that is zero."}</p>
      <label>Balances as of the end of<input type="date" name="date" required value="${filled?.date || lastYearEnd}"></label>
      <p>Use the day before your first entry in Ledger. The end of a month or year is easiest.</p>
      <div class="openRow openHead"><b>Account</b><b>Debit</b><b>Credit</b></div>
      ${Object.entries(groups).map(([kind,label]) => `<h3>${label}</h3>${accounts.filter(a => a.kind === kind).map(a =>
        `<div class="openRow" data-code="${a.code}"><span>${a.code} · ${esc(a.name)}</span>${['Debit','Credit'].map(side =>
          `<input inputmode="decimal" maxlength="13" placeholder="0.00" aria-label="${side} for ${esc(a.name)}">`).join('')}</div>`).join('')}`).join('')}
      <h3>Unpaid invoices and bills</h3>
      <p>List each one still unpaid on that date, so you can record its payment later. These replace the accounts receivable and accounts payable balances.</p>
      <div id="openDocs"></div>
      <button type="button" data-new="invoice">+ Unpaid invoice</button> <button type="button" data-new="bill">+ Unpaid bill</button>
      <p id="openTotals" class="openTotals" aria-live="polite"></p>
      <label id="openOffset" hidden>Put the difference in<select name="offset"><option value="">Choose an equity account, or correct the balances</option>
      ${equity.map(a => `<option value="${a.code}">${a.code} · ${esc(a.name)}</option>`).join('')}</select></label>
      <footer><button class="primary">Post opening balances</button></footer>`)

    const read = () => {
      const lines = [...dialog.querySelectorAll('[data-code]')].map(row => {
        const [debit,credit] = [...row.querySelectorAll('input')].map(i => i.value.trim())
        return {code:row.dataset.code,debit,credit}
      }).filter(l => l.debit || l.credit)
      const documents = [...find('#openDocs').children].map(row => ({kind:row.dataset.kind,
        ...Object.fromEntries([...row.querySelectorAll('input')].map(i => [i.dataset.field,i.value.trim()]))}))
      return {lines,documents}
    }
    function update() {
      const {lines,documents} = read()
      const amounts = [...lines.flatMap(l => [l.debit,l.credit]),...documents.map(d => d.amount)].filter(Boolean)
      if (!amounts.every(valid)) {
        find('#openTotals').textContent = 'Use positive amounts with up to two decimal places.'
        return
      }
      let debit = 0n, credit = 0n
      for (const l of lines) {
        debit += cents(l.debit || '0')
        credit += cents(l.credit || '0')
      }
      for (const d of documents) {
        if (d.kind === 'invoice') debit += cents(d.amount || '0')
        else credit += cents(d.amount || '0')
      }
      const gap = debit-credit
      find('#openTotals').textContent = `Debits ${money(debit)} · Credits ${money(credit)} · `+
        (gap ? 'Difference '+money(gap < 0n ? -gap : gap) : 'Balanced')
      find('#openOffset').hidden = !gap
      if (!gap) find('[name=offset]').value = ''
    }
    function addDocument(kind,given) {
      const row = document.createElement('div')
      const box = (label,field,type='text',more='') => `<label>${label}<input data-field="${field}" type="${type}" required ${more}></label>`
      row.className = 'openDoc'
      row.dataset.kind = kind
      row.innerHTML = `<b>${kind === 'invoice' ? 'Invoice' : 'Bill'}</b>${box(kind === 'invoice' ? 'Customer' : 'Vendor','party','text','maxlength="100"')}
        ${box('Number','number','text','maxlength="40"')}${box('Issued','issued','date')}${box('Due','due','date')}
        ${box('Unpaid amount','amount','text','inputmode="decimal" maxlength="13" placeholder="0.00"')}
        <button type="button" aria-label="Remove ${kind}">×</button>`
      row.lastElementChild.onclick = () => { row.remove(); update() }
      find('#openDocs').append(row)
      if (given) row.querySelectorAll('input').forEach(i => { i.value = given[i.dataset.field] })
      else row.querySelector('input').focus()
    }
    dialog.querySelectorAll('[data-new]').forEach(button => button.onclick = () => addDocument(button.dataset.new))
    if (filled) {
      for (const [code,n] of Object.entries(filled.lines)) {
        const row = find(`[data-code="${code}"]`)
        if (n) row.querySelectorAll('input')[n > 0n ? 0 : 1].value = decimal(n < 0n ? -n : n)
      }
      filled.documents.forEach(d => addDocument(d.kind,d))
    }
    find('form').oninput = update
    find('form').onsubmit = event => {
      event.preventDefault()
      find('#openingError').textContent = ''
      send({...read(),date:find('[name=date]').value,offset:find('[name=offset]').value || null,request_id:token})
    }
    update()
  }

  return filled => {
    const {opening} = getBooks() || {}
    if (!getBooks()) return
    if (opening) entered(opening)
    else enter(filled)
  }
}
