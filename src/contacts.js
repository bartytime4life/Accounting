function createContactsPanel({escapeText:esc,money,table,load}) {
  const dialog = document.querySelector('#billingDialog')
  let kind = 'customer'

  return function show(view,books) {
    const owed = new Map()
    for (const d of books.documents) {
      if (d.void_entry) continue
      const paid = d.payments.reduce((n,p) => n+BigInt(p.cents),0n)
      owed.set(d.contact,(owed.get(d.contact) || 0n)+BigInt(d.total)-paid)
    }
    const root = document.createElement('div')
    root.className = 'contacts'
    root.innerHTML = `<div class="billTop"><div class="actions">${['customer','vendor'].map(k =>
        `<button data-kind="${k}" aria-pressed="${k === kind}">${k === 'customer' ? 'Customers' : 'Vendors'}</button>`).join('')}</div>
      <button class="primary" id="newContact">+ New ${kind}</button></div>
      <input type="search" id="contactSearch" placeholder="Search name, email or phone" aria-label="Search ${kind}s"><div id="contactList"></div>`
    view.replaceChildren(root)
    const all = books.contacts.filter(c => c.kind === kind)

    function list() {
      const q = root.querySelector('#contactSearch').value.trim().toLowerCase()
      const rows = all.filter(c => [c.name,c.email,c.phone].join(' ').toLowerCase().includes(q)).map(c => `<tr>
        <td><b>${esc(c.name)}</b>${c.active ? '' : ' <small>Inactive</small>'}${c.exempt ? ' <small>Tax exempt</small>' : ''}</td>
        <td>${esc(c.email)}<br>${esc(c.phone)}</td><td>${c.terms === null ? '' : c.terms ? c.terms+' days' : 'On receipt'}</td>
        <td>${money(owed.get(c.id) || 0n)}</td><td><button data-edit="${c.id}">Edit</button></td></tr>`).join('')
      root.querySelector('#contactList').innerHTML = rows ? table(['Name','Contact','Terms',kind === 'customer' ? 'Owes you' : 'You owe',''],rows)
        : `<p class="empty">${all.length ? 'No matches.' : `No ${kind}s yet. Posting ${kind === 'customer' ? 'an invoice' : 'a bill'} also saves one here.`}</p>`
    }

    function edit(c) {
      const box = (label,name,type,max) => `<label>${label}<input name="${name}" type="${type}" maxlength="${max}" value="${esc(c?.[name] ?? '')}"></label>`
      dialog.innerHTML = `<div class="bar"><h2>${c ? 'Edit' : 'New'} ${kind}</h2><button type="button" id="shut" aria-label="Close">×</button></div>
        <form><label>Name<input name="name" required maxlength="100" value="${esc(c?.name ?? '')}"></label>
        <div class="docFields">${box('Email','email','email',254)}${box('Phone','phone','tel',40)}</div>
        <label>Address<textarea name="address" rows="3" maxlength="300">${esc(c?.address ?? '')}</textarea></label>
        <label>Payment terms in days (optional)<input name="terms" type="number" min="0" max="365" value="${c?.terms ?? ''}"></label>
        ${kind === 'customer' ? `<label class="tick"><input type="checkbox" name="exempt" ${c?.exempt ? 'checked' : ''}>Exempt from sales tax</label>` : ''}
        ${c ? `<label class="tick"><input type="checkbox" name="active" ${c.active ? 'checked' : ''}>Active, so it's suggested on new ${kind === 'customer' ? 'invoices' : 'bills'}</label>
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
            exempt:!!data.exempt,active:c ? !!data.active : true})})
          if (!response.ok) throw Error(await response.json())
          dialog.close()
          await load()
        } catch (error) {
          dialog.querySelector('[role=alert]').textContent = error instanceof TypeError ? 'Save unconfirmed. Reload and check before retrying.' : error.message
        } finally { button.disabled = false }
      }
    }

    root.querySelector('#contactSearch').oninput = list
    root.onclick = event => {
      const button = event.target.closest('button')
      if (!button) return
      if (button.dataset.kind) {
        kind = button.dataset.kind
        show(view,books)
      } else if (button.id === 'newContact') edit()
      else edit(all.find(c => c.id === Number(button.dataset.edit)))
    }
    list()
  }
}
