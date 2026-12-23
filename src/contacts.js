// Payments to one person in a year that call for a Form 1099-NEC, in cents. The IRS adjusts it for inflation after 2026.
const contractorLimit = year => year < 2026 ? 60000n : 200000n

// What each vendor was paid in a year, by the date of the payment. Card companies report card payments themselves.
function contractorTotals(books,year) {
  const inYear = day => day.slice(0,4) === String(year)
  const cards = new Set(books.accounts.filter(a => a.kind === 'Liability').map(a => a.code))
  const vendors = new Map(books.contacts.filter(c => c.kind === 'vendor').map(c => [c.id,{...c,paid:0n,card:0n,payments:[]}]))
  const linked = new Set(books.reversals.flatMap(r => [r.id,r.entry]))
  for (const d of books.documents) {
    linked.add(d.id)
    if (d.void_entry) linked.add(d.void_entry)
    const vendor = d.kind === 'bill' && vendors.get(d.contact)
    const add = (day,cents,card,what) => {
      if (!vendor || !inYear(day)) return
      vendor[card ? 'card' : 'paid'] += cents
      vendor.payments.push({day,cents,card,what,number:d.number})
    }
    for (const p of d.payments) {
      linked.add(p.id)
      add(p.day,BigInt(p.cents),cards.has(p.code),'Payment')
    }
    // Money that came back on a bill paid only by card was never part of the other total.
    const card = d.payments.length > 0 && d.payments.every(p => cards.has(p.code))
    for (const c of d.credits) {
      linked.add(c.id)
      if (!c.refund_entry) continue
      linked.add(c.refund_entry)
      add(c.day,-BigInt(c.refund),card,'Refund')
    }
  }
  const all = [...vendors.values()], limit = contractorLimit(year)
  for (const v of all) v.payments.sort((a,b) => a.day < b.day ? -1 : a.day > b.day ? 1 : 0)
  const chosen = all.filter(v => v.contractor)
  // Money that left a bank account without a bill isn't tied to a vendor. The description may still name one.
  const cash = new Set(books.accounts.filter(a => a.role === 'Cash').map(a => a.code))
  const loose = books.entries.filter(e => inYear(e.day) && !e.opening && !linked.has(e.id)).flatMap(e => {
    const out = -e.lines.filter(l => cash.has(l.code)).reduce((n,l) => n+BigInt(l.cents),0n)
    const vendor = out > 0n && chosen.find(v => e.memo.toLowerCase().includes(v.name.toLowerCase()))
    return vendor ? [{id:e.id,day:e.day,memo:e.memo,cents:out,vendor:vendor.name}] : []
  })
  return {limit,chosen,loose,others:all.filter(v => !v.contractor && v.paid >= limit)}
}

function contractorCsv(year,{chosen,limit}) {
  const quote = value => '"'+(/^\s*[=+@-]/.test(value) ? "'" : '')+value.replaceAll('"','""')+'"'
  const amount = n => (n < 0n ? '-' : '')+(n < 0n ? -n : n)/100n+'.'+String((n < 0n ? -n : n)%100n).padStart(2,'0')
  return [['Year','Name','Address','Email','Paid','Paid by card','Reaches 1099 amount'].map(quote).join(','),
    ...chosen.map(v => [quote(String(year)),quote(v.name),quote(v.address),quote(v.email),amount(v.paid),amount(v.card),quote(v.paid >= limit ? 'Yes' : 'No')].join(','))].join('\r\n')+'\r\n'
}
if (typeof module !== 'undefined') module.exports = {contractorTotals,contractorCsv}

function createContactsPanel({escapeText:esc,money,table,load,jobs}) {
  const dialog = document.querySelector('#billingDialog')
  let kind = 'customer', year = null

  function edit(c,kind) {
    const box = (label,name,type,max) => `<label>${label}<input name="${name}" type="${type}" maxlength="${max}" value="${esc(c?.[name] ?? '')}"></label>`
    dialog.innerHTML = `<div class="bar"><h2>${c ? 'Edit' : 'New'} ${kind}</h2><button type="button" id="shut" aria-label="Close">×</button></div>
      <form><label>Name<input name="name" required maxlength="100" value="${esc(c?.name ?? '')}"></label>
      <div class="docFields">${box('Email','email','email',254)}${box('Phone','phone','tel',40)}</div>
      <label>Address<textarea name="address" rows="3" maxlength="300">${esc(c?.address ?? '')}</textarea></label>
      <label>Payment terms in days (optional)<input name="terms" type="number" min="0" max="365" value="${c?.terms ?? ''}"></label>
      ${kind === 'customer' ? `<label class="tick"><input type="checkbox" name="exempt" ${c?.exempt ? 'checked' : ''}>Exempt from sales tax</label>`
        : `<label class="tick"><input type="checkbox" name="contractor" ${c?.contractor ? 'checked' : ''}>Contractor who may need a 1099</label>`}
      ${c ? `<label class="tick"><input type="checkbox" name="active" ${c.active ? 'checked' : ''}>Active, so it can be used on new ${kind === 'customer' ? 'invoices' : 'bills'}</label>
        <p>Invoices and bills already posted keep the name they were issued with.</p>` : ''}
      <p role="alert"></p><footer><button class="primary">Save ${kind}</button></footer></form>`
    dialog.onclick = null
    dialog.querySelector('#shut').onclick = () => dialog.close()
    if (!dialog.open) dialog.showModal()
    dialog.querySelector('form').onsubmit = async event => {
      event.preventDefault()
      const data = Object.fromEntries(new FormData(event.target)), button = event.submitter
      button.disabled = true
      try {
        const response = await fetch('contacts',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
          ...data,kind,id:c?.id ?? null,terms:data.terms === '' ? null : Number(data.terms),
          exempt:!!data.exempt,contractor:!!data.contractor,active:c ? !!data.active : true})})
        if (!response.ok) throw Error(await response.json())
        dialog.close()
        await load()
      } catch (error) {
        dialog.querySelector('[role=alert]').textContent = error instanceof TypeError ? 'Save unconfirmed. Reload and check before retrying.' : error.message
      } finally { button.disabled = false }
    }
  }

  function contractors(view,books) {
    const today = new Date(), current = today.getFullYear()
    year ??= today.getMonth() < 3 ? current-1 : current // Forms for a year are made at the start of the next one.
    const years = [...new Set([current,current-1,year,...books.entries.map(e => Number(e.day.slice(0,4))).filter(y => y <= current)])].sort((a,b) => b-a)
    const totals = contractorTotals(books,year), {limit,chosen,loose,others} = totals
    const signed = n => n < 0n ? '−'+money(-n) : money(n), whole = money(limit).replace('.00','')
    const root = document.createElement('div')
    root.className = 'contacts contractors'
    root.innerHTML = `<div class="billTop"><div class="actions"><button data-kind="customer" aria-pressed="false">Customers</button><button data-kind="vendor" aria-pressed="false">Vendors</button>
        <button data-kind="jobs" aria-pressed="false">Jobs</button><button data-kind="1099" aria-pressed="true">1099 totals</button></div>
      <div class="actions"><label>Year <select id="contractorYear">${years.map(y => `<option ${y === year ? 'selected' : ''}>${y}</option>`).join('')}</select></label>
        <button id="contractorCsv" ${chosen.length ? '' : 'disabled'}>Download CSV</button></div></div>
      <p>What you paid each contractor in ${year}. In general, a contractor paid ${whole} or more for services needs a Form 1099-NEC by January 31.${year > 2026 ? ' The IRS can raise that amount each year, so check it.' : ''}</p>
      ${chosen.length ? table(['Contractor','Payments','By card','Paid'],chosen.map(v => `<tr><td><b>${esc(v.name)}</b>${v.address ? '' : '<br><small>No address saved</small>'}</td>
        <td>${v.payments.length ? `<details><summary>${v.payments.length}</summary>${v.payments.map(p => `<div>${dayLabel(p.day)} · ${p.what} · Bill ${esc(p.number)} · ${signed(p.cents)}${p.card ? ' by card' : ''}</div>`).join('')}</details>` : 'None'}</td>
        <td>${signed(v.card)}</td><td><b>${signed(v.paid)}</b><br><small>${v.paid >= limit ? '1099 likely needed' : 'Below '+whole}</small></td></tr>`).join(''))
        : '<p class="empty">No contractors marked yet. Under Vendors, edit each one and tick “Contractor who may need a 1099”.</p>'}
      ${others.length ? `<h3>Not marked as contractors</h3><p>You paid these vendors ${whole} or more. Mark any that did work for you.</p>
        ${table(['Vendor','Paid',''],others.map(v => `<tr><td>${esc(v.name)}</td><td>${signed(v.paid)}</td><td><button data-edit="${v.id}">Edit</button></td></tr>`).join(''))}` : ''}
      ${loose.length ? `<h3>Payments not counted above</h3><p>These name a contractor but weren't recorded on a bill. Add them yourself if they were for services.</p>
        ${table(['Date','Entry','Amount'],loose.map(e => `<tr><td>${dayLabel(e.day)}</td><td>#${e.id} · ${esc(e.memo)}</td><td>${money(e.cents)}</td></tr>`).join(''))}` : ''}
      <ul class="notes"><li>Only payments recorded on bills count. Add anything paid before you started using Ledger.</li>
        <li>Card payments are left out because the card company reports them. The same goes for services such as PayPal, so take those out if they came from a bank account.</li>
        <li>Take out payments that were only for goods. Most corporations don't need a form, but law firms do.</li>
        <li>Ledger doesn't store tax ID numbers or file forms. Ask each contractor for a Form W-9.</li></ul>`
    view.replaceChildren(root)
    root.querySelector('#contractorYear').onchange = event => {
      year = Number(event.target.value)
      contractors(view,books)
    }
    root.onclick = event => {
      const button = event.target.closest('button')
      if (button?.id === 'contractorCsv') {
        const a = document.createElement('a')
        a.download = `contractors_${year}.csv`
        a.href = URL.createObjectURL(new Blob(['\uFEFF',contractorCsv(year,totals)],{type:'text/csv;charset=utf-8'}))
        a.click()
        setTimeout(() => URL.revokeObjectURL(a.href),30000)
      } else if (button?.dataset.edit) edit(books.contacts.find(c => c.id === Number(button.dataset.edit)),'vendor')
      else if (button?.dataset.kind) {
        kind = button.dataset.kind
        show(view,books)
      }
    }
  }

  function show(view,books) {
    if (kind === '1099') return contractors(view,books)
    if (kind === 'jobs') {
      view.innerHTML = `<div class="contacts jobs"><div class="billTop"><div class="actions"><button data-kind="customer" aria-pressed="false">Customers</button><button data-kind="vendor" aria-pressed="false">Vendors</button>
        <button data-kind="jobs" aria-pressed="true">Jobs</button><button data-kind="1099" aria-pressed="false">1099 totals</button></div><button class="primary" id="newContact">+ New job</button></div></div>`
      const root = view.firstElementChild, open = jobs(root,books)
      root.onclick = event => {
        const button = event.target.closest('button')
        if (button?.dataset.kind) {
          kind = button.dataset.kind
          show(view,books)
        } else if (button) open(Number(button.dataset.job) || null)
      }
      return
    }
    const owed = new Map()
    for (const d of books.documents) {
      if (d.void_entry) continue
      owed.set(d.contact,(owed.get(d.contact) || 0n)+documentSums(d).balance)
    }
    const root = document.createElement('div')
    root.className = 'contacts'
    root.innerHTML = `<div class="billTop"><div class="actions">${['customer','vendor'].map(k =>
        `<button data-kind="${k}" aria-pressed="${k === kind}">${k === 'customer' ? 'Customers' : 'Vendors'}</button>`).join('')}<button data-kind="jobs" aria-pressed="false">Jobs</button><button data-kind="1099" aria-pressed="false">1099 totals</button></div>
      <button class="primary" id="newContact">+ New ${kind}</button></div>
      <input type="search" id="contactSearch" placeholder="Search name, email or phone" aria-label="Search ${kind}s"><div id="contactList"></div>`
    view.replaceChildren(root)
    const all = books.contacts.filter(c => c.kind === kind)

    function list() {
      const q = root.querySelector('#contactSearch').value.trim().toLowerCase()
      const rows = all.filter(c => [c.name,c.email,c.phone].join(' ').toLowerCase().includes(q)).map(c => `<tr>
        <td><b>${esc(c.name)}</b>${c.active ? '' : ' <small>Inactive</small>'}${c.exempt ? ' <small>Tax exempt</small>' : ''}${c.contractor ? ' <small>Contractor</small>' : ''}</td>
        <td>${esc(c.email)}<br>${esc(c.phone)}</td><td>${c.terms === null ? '' : c.terms ? c.terms+' days' : 'On receipt'}</td>
        <td>${money(owed.get(c.id) || 0n)}</td><td><button data-edit="${c.id}">Edit</button></td></tr>`).join('')
      root.querySelector('#contactList').innerHTML = rows ? table(['Name','Contact','Terms',kind === 'customer' ? 'Owes you' : 'You owe',''],rows,'slim buttoned')
        : `<p class="empty">${all.length ? 'No matches.' : `No ${kind}s yet. Posting ${kind === 'customer' ? 'an invoice' : 'a bill'} also saves one here.`}</p>`
    }

    root.querySelector('#contactSearch').oninput = list
    root.onclick = event => {
      const button = event.target.closest('button')
      if (!button) return
      if (button.dataset.kind) {
        kind = button.dataset.kind
        show(view,books)
      } else if (button.id === 'newContact') edit(null,kind)
      else edit(all.find(c => c.id === Number(button.dataset.edit)),kind)
    }
    list()
  }
  return show
}
