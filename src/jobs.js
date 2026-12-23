// Which job each entry is on. A void, credit or reversal follows the entry it corrects.
function entryJobs(books) {
  const on = new Map(books.entry_jobs.map(({entry,job}) => [entry,job]))
  const follow = (entry,source) => { if (entry && on.has(source)) on.set(entry,on.get(source)) }
  for (const d of books.documents) {
    follow(d.void_entry,d.id)
    for (const c of d.credits) follow(c.id,d.id)
  }
  for (const {id,entry} of books.reversals) follow(id,entry)
  return on
}

// Income, costs and profit of each job, for all dates.
function jobTotals(books) {
  const on = entryJobs(books), kinds = new Map(books.accounts.map(a => [a.code,a.kind]))
  const totals = new Map(books.jobs.map(j => [j.id,{...j,income:0n,costs:0n,entries:[]}]))
  for (const e of books.entries) {
    const job = totals.get(on.get(e.id))
    if (!job) continue
    let effect = 0n
    for (const l of e.lines) {
      const kind = kinds.get(l.code)
      if (kind === 'Revenue') job.income -= BigInt(l.cents)
      else if (kind === 'Expense') job.costs += BigInt(l.cents)
      else continue
      effect -= BigInt(l.cents)
    }
    job.entries.push({id:e.id,day:e.day,memo:e.memo,effect})
  }
  return [...totals.values()].map(j => ({...j,profit:j.income-j.costs}))
}
if (typeof module !== 'undefined') module.exports = {entryJobs,jobTotals}

function createJobsPanel({escapeText:esc,money,table,load}) {
  const dialog = document.querySelector('#billingDialog'), readOnly = document.documentElement.dataset.role === 'accountant'
  const signed = n => n < 0n ? '−'+money(-n) : money(n)

  function panel(title,body,submit,send) {
    dialog.innerHTML = `<div class="bar"><h2>${esc(title)}</h2><button type="button" id="shut" aria-label="Close">×</button></div>
      <form>${body}<p role="alert"></p>${submit ? `<footer><button class="primary">${submit}</button></footer>` : ''}</form>`
    dialog.onclick = null
    dialog.querySelector('#shut').onclick = () => dialog.close()
    if (!dialog.open) dialog.showModal()
    dialog.scrollTop = 0
    dialog.querySelector('form').onsubmit = event => {
      event.preventDefault()
      if (send) run(() => send(Object.fromEntries(new FormData(event.target))))
    }
  }

  async function run(build) {
    dialog.inert = true
    try {
      const response = await fetch('jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(build())})
      if (!response.ok) throw Error(await response.json())
      dialog.close()
      await load()
    } catch (error) {
      dialog.querySelector('[role=alert]').textContent = error instanceof TypeError ? 'Save unconfirmed. Reload and check before retrying.' : error.message
    } finally { dialog.inert = false }
  }

  function edit(books,j) {
    const customers = books.contacts.filter(c => c.kind === 'customer' && (c.active || c.id === j?.contact))
    panel(j ? 'Edit job' : 'New job',`<label>Name<input name="name" required maxlength="100" value="${esc(j?.name ?? '')}" placeholder="Smith kitchen"></label>
      <label>Customer (optional)<select name="contact"><option value="">None</option>${customers.map(c => `<option value="${c.id}" ${c.id === j?.contact ? 'selected' : ''}>${esc(c.name)}</option>`).join('')}</select></label>
      ${j ? `<label class="tick"><input type="checkbox" name="active" ${j.active ? 'checked' : ''}>Active, so it's offered on new invoices and bills</label>` : ''}`,'Save job',
    data => ({id:j?.id ?? null,name:data.name,contact:data.contact ? Number(data.contact) : null,active:j ? !!data.active : true}))
  }

  function details(books,j) {
    // Only what was put on the job can come off. The rest follows it.
    const direct = new Set(books.entry_jobs.map(e => e.entry))
    const rows = j.entries.map(e => `<tr><td>${esc(e.memo)}<small>${dayLabel(e.day)} · #${e.id}</small></td><td>${signed(e.effect)}</td>
      ${readOnly ? '' : `<td>${direct.has(e.id) ? `<button type="button" data-off="${e.id}">Remove</button>` : ''}</td>`}</tr>`).join('')
    const figure = (name,n) => `<div><span>${name}</span><b>${signed(n)}</b></div>`
    panel(j.name,`<div class="metrics">${figure('Income',j.income)}${figure('Costs',j.costs)}${figure('Profit',j.profit)}</div>
      ${rows ? table(['Entry','Profit',...(readOnly ? [] : [''])],rows,'slim effects') : '<p>Nothing on this job yet.</p>'}
      ${readOnly ? '' : '<div class="actions"><button type="button" class="primary" id="addEntries">Add entries</button><button type="button" id="editJob">Edit job</button></div>'}`)
    if (readOnly) return
    dialog.querySelector('#addEntries').onclick = () => add(books,j)
    dialog.querySelector('#editJob').onclick = () => edit(books,j)
    for (const button of dialog.querySelectorAll('[data-off]')) button.onclick = () => run(() => ({entries:[Number(button.dataset.off)],job:null}))
  }

  function add(books,j) {
    const on = entryJobs(books), kinds = new Map(books.accounts.map(a => [a.code,a.kind]))
    const follows = new Set([...books.reversals.map(r => r.id),...books.documents.flatMap(d => [d.void_entry,...d.credits.map(c => c.id)])])
    const free = books.entries.flatMap(e => {
      const lines = e.lines.filter(l => ['Revenue','Expense'].includes(kinds.get(l.code)))
      return on.has(e.id) || follows.has(e.id) || !lines.length ? [] : [{...e,effect:lines.reduce((n,l) => n-BigInt(l.cents),0n)}]
    })
    const chosen = new Set()
    panel('Add to '+j.name,`<p>These have income or costs and aren't on a job yet.</p><input type="search" id="jobFind" placeholder="Search description, date or number" aria-label="Search entries">
      <div id="jobEntries"></div>`,'Add to job',() => {
      if (!chosen.size) throw Error('Choose at least one entry.')
      return {entries:[...chosen],job:j.id}
    })
    const box = dialog.querySelector('#jobEntries'), find = dialog.querySelector('#jobFind')
    function list() {
      const q = find.value.trim().toLowerCase(), found = free.filter(e => `#${e.id} ${e.day} ${dayLabel(e.day)} ${e.memo}`.toLowerCase().includes(q))
      box.innerHTML = found.slice(0,100).map(e => `<label class="tick"><input type="checkbox" value="${e.id}" ${chosen.has(e.id) ? 'checked' : ''}>
        <span>${esc(e.memo)}<small>${dayLabel(e.day)} · #${e.id} · ${signed(e.effect)}</small></span></label>`).join('') || '<p>No matching entries.</p>'
      if (found.length > 100) box.insertAdjacentHTML('beforeend',`<p>${found.length-100} more. Search to narrow the list.</p>`)
    }
    find.oninput = list
    find.onkeydown = event => { if (event.key === 'Enter') event.preventDefault() }
    box.onchange = event => event.target.checked ? chosen.add(Number(event.target.value)) : chosen.delete(Number(event.target.value))
    list()
  }

  // Draws the list into the Contacts page, below its tabs.
  return function show(root,books) {
    const jobs = jobTotals(books), names = new Map(books.contacts.map(c => [c.id,c.name]))
    const most = jobs.reduce((n,j) => [n,j.income,j.costs].reduce((a,b) => a > b ? a : b),1n)
    const margin = j => j.income > 0n ? `<small>Profit margin ${percentOf(j.profit,j.income,0)}</small>` : ''
    const rows = jobs.map(j => `<tr><td><button class="link" data-job="${j.id}">${esc(j.name)}</button><small>${[esc(names.get(j.contact) ?? ''),j.active ? '' : 'Finished'].filter(Boolean).join(' · ')}</small></td>
      <td>${pairBar([{value:j.income,color:'income'},{value:j.costs,color:'expense'}],most)}${margin(j)}</td><td class="income" data-label="Income">${signed(j.income)}</td><td class="expense" data-label="Costs">${signed(j.costs)}</td><td class="main"><b${j.profit < 0n ? ' class="warning"' : ''}>${signed(j.profit)}</b></td></tr>`).join('')
    root.insertAdjacentHTML('beforeend',`${rows ? table(['Job','Income and costs','<i class="key income"></i> Income','<i class="key expense"></i> Costs','Profit'],rows,'cards') : '<p class="empty">No jobs yet. Add one to see what each piece of work earns.</p>'}
      <p><small>For all dates, including invoices and bills that aren't paid yet. To see one period, open Income statement and set Columns to By job.</small></p>`)
    return id => id ? details(books,jobs.find(j => j.id === id)) : edit(books)
  }
}
