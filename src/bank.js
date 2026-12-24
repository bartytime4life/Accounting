// Accounts a bank transaction can go to, most likely types first. Invoices, bills and carried balances have their own list.
function sortGroups(accounts,bank,incoming,card=false) {
  const kinds = card && incoming ? ['Asset','Expense','Liability','Equity','Revenue'] : incoming ? ['Revenue','Equity','Liability','Asset','Expense'] : ['Expense','Asset','Liability','Equity','Revenue']
  return kinds.map(kind => [kind,accounts.filter(a => a.kind === kind && a.code !== bank && !['1100','2000','3900'].includes(a.code))]).filter(g => g[1].length)
}
if (typeof module !== 'undefined') module.exports = {sortGroups}

function createBankPanel({escapeText:esc,money,table,load,record}) {
  let code, id, everyAccount, accounts, root, state, draft, version=0
  const dollars = n => BigInt(n)<0n ? '−'+money(-BigInt(n)) : money(BigInt(n))
  // What is owed on a card is below zero in the ledger, and is shown as a positive balance.
  const card = () => accounts.find(a=>a.code===code)?.kind==='Liability'
  const balance = n => card() ? -BigInt(n) : BigInt(n)
  const decimal = n => dollars(n).replace(/[,$]/g,'').replace('−','-')
  const ref = key => root.querySelector('#'+key)
  const option = (value,text,selected) =>
    `<option value="${value}" ${selected?'selected':''}>${esc(text)}</option>`
  const metric = (label,value) => `<div><span>${label}</span><b>${dollars(value)}</b></div>`
  const action = (text,type,key='',disabled=false) =>
    `<button type="button" data-do="${type}" data-key="${key}" ${disabled?'disabled':''}>${text}</button>`

  async function api(action,values={}) {
    const response = await fetch('bank',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({action,code,id,...values})})
    const data = await response.json()
    if (!response.ok) throw Error(data)
    return data
  }

  function error(e) {
    const msg = ref('bankError')
    if (msg) {
      msg.textContent = e.message
      msg.scrollIntoView({block:'nearest'})
    }
  }

  async function refresh() {
    const current = ++version
    const data = await api('state')
    if (current!==version || !root.isConnected) return
    state = data
    id = state.id
    const latest = state.history[0]
    const selected = state.history.find(s=>s.id===id)
    root.innerHTML = `<div class="bankBar">
      <label>Account<select id="bankAccount">${[['Bank and other assets','Asset'],['Credit cards and loans','Liability']].map(([label,kind])=>
        `<optgroup label="${label}">${accounts.filter(a=>a.kind===kind).map(a=>option(a.code,a.code+' · '+a.name,code===a.code)).join('')}</optgroup>`).join('')}</select></label>
      ${latest?`<label>Statement<select id="statement">${state.history.map(s=>option(s.id,dayLabel(s.start)+' – '+dayLabel(s.end)+(s.finished?' · Reconciled':' · Draft'),s.id===id)).join('')}</select></label>`:''}
      ${latest?.finished?'<button class="primary" data-do="new">Import statement</button>':''}
      </div><p id="bankError" role="alert"></p><div id="bankBody"></div>`
    ref('bankAccount').onchange = event => {
      code = event.target.value
      id = null
      refresh().catch(error)
    }
    if (latest) {
      ref('statement').onchange = event => {
        id = Number(event.target.value)
        refresh().catch(error)
      }
      display(selected)
    } else begin()
  }

  function begin() {
    draft = null
    const newButton = root.querySelector('[data-do="new"]')
    if (newButton) newButton.hidden=true
    const latest = state.history[0]
    let start = '', opening = ''
    if (latest) {
      const next = new Date(latest.end+'T00:00:00Z')
      next.setUTCDate(next.getUTCDate()+1)
      start = next.toISOString().slice(0,10)
      opening = decimal(balance(latest.ending))
    }
    ref('bankError').textContent=''
    ref('bankBody').innerHTML = `<form id="importForm">
      <h2>Import a ${card()?'card':'bank'} statement</h2>
      <p>Download the transactions from your bank's website as CSV, QFX, QBO or OFX and choose the file as it is.
      Enter the dates and balances from the statement. Transactions outside those dates are left out.${card()?' Enter what you owe as a positive amount.':''}</p>
      <div class="bankFields">
      <label>From<input type="date" name="start" required value="${start}" ${latest?'readonly':''}></label>
      <label>Through<input type="date" name="end" required></label>
      <label>${card()?'Previous balance owed':'Opening balance'}<input name="opening" required placeholder="0.00" value="${opening}" ${latest?'readonly':''}></label>
      <label>${card()?'New balance owed':'Ending balance'}<input name="ending" required placeholder="0.00"></label>
      <label>Date order in the file<select name="order"><option value="MDY">Month first (01/31/2026)</option><option value="DMY">Day first (31/01/2026)</option></select></label>
      <label>Bank file<input id="file" type="file" accept=".csv,.qfx,.qbo,.ofx,.txt,text/csv" required></label></div>
      <button class="primary">Preview statement</button> ${latest?action('Cancel','cancel'):''}
      <p>Preview and import leave journal balances unchanged. Only the parsed bank rows are saved.</p>
      </form><div id="preview"></div>`
    const form = ref('importForm')
    form.oninput = () => {
      draft=null
      ref('preview').replaceChildren()
      ref('bankError').textContent=''
    }
    form.onsubmit = async event => {
      event.preventDefault()
      const current=version
      try {
        const file = ref('file').files[0]
        if (file.size>3000000) throw Error('Choose a file under 3 MB.')
        const payload = Object.fromEntries(new FormData(form))
        form.inert=true
        const bytes = await file.arrayBuffer()
        // Older bank files use the Windows alphabet instead of UTF-8.
        try {payload.csv = new TextDecoder('utf-8',{fatal:true}).decode(bytes)} catch {payload.csv = new TextDecoder('windows-1252').decode(bytes)}
        if (current!==version || !form.isConnected) return
        const data = await api('preview',payload)
        if (current!==version || !form.isConnected) return
        draft = payload
        const repeats = data.rows.some(r=>r.duplicate)
        ref('bankError').textContent=''
        ref('preview').innerHTML = `<h3>${data.rows.length} ${card()?'card':'bank'} transactions · Net ${dollars(data.net)}</h3>
          ${card()?'<p>Charges are negative. Payments and refunds are positive.</p>':''}
          ${data.outside?`<p>${data.outside===1?'1 transaction':data.outside+' transactions'} outside the statement dates left out.</p>`:''}
          ${table(['Date','Description','Transaction ID','Amount'],data.rows.map(r=>
            `<tr><td>${dayLabel(r.day)}</td><td>${esc(r.memo)} ${r.duplicate?'<b class="warning">Possible duplicate</b>':''}</td><td>${esc(r.ref)}</td><td>${dollars(r.cents)}</td></tr>`).join(''),'slim')}
          <div class="bankBar">${data.gap!=='0'?`<b role="alert">Difference ${dollars(data.gap)}. Check the amounts, dates and file before importing.</b>`:
            (repeats?'<label class="accept"><input type="checkbox" id="keep"> I checked the repeated rows and want to keep them.</label>':'')+
            action('Import statement','import','',repeats)}</div>`
        if (ref('keep')) ref('keep').onchange = e => {
          root.querySelector('[data-do="import"]').disabled=!e.target.checked
        }
        ref('preview').scrollIntoView({block:'start'})
      } catch(e) {error(e)} finally {form.inert=false}
    }
  }

  function display(s) {
    const d=state.detail
    const available = d.ledger.filter(l=>!l.matched && !l.opening)
    const pending = d.rows.filter(r=>!r.entry)
    const earlier = d.first ? d.ledger.filter(l=>l.day<s.start && !l.matched) : []
    const entryLabel = l=>`#${l.id} · ${dayLabel(l.day)} · ${l.memo}`
    const byId = new Map(d.ledger.map(l=>[l.id,l]))
    const ledgerRows = items => table(['Date','Journal posting','Status','Amount'],items.map(l=>
      `<tr><td>${dayLabel(l.day)}</td><td><button class="link" data-entry="${l.id}">#${l.id} · ${esc(l.memo)}</button></td>
      <td>${!s.finished && d.first && l.day<s.start ? action(l.opening?'Undo opening':'Mark as opening','opening',l.id) : l.opening?'Opening':'Outstanding'}</td>
      <td>${dollars(l.cents)}</td></tr>`).join(''),'slim')
    const candidates = new Map()
    for (const l of available) {
      if (!candidates.has(l.cents)) candidates.set(l.cents,[])
      candidates.get(l.cents).push(l)
    }
    const bankRows = d.rows.map(r=>{
      const matches = candidates.get(r.cents) || []
      const linked = r.entries.map(key=>byId.get(key))
      const several = !linked.length && available.length>1 ? action('Match several','several',r.id) : ''
      const control = linked.length ? `${linked.map(l=>`<button class="link" data-entry="${l.id}">${esc(entryLabel(l))}</button>`).join(' ')} ${s.finished?'':action('Undo','undo',r.id)}` :
        matches.length ? `<select id="pick${r.id}" aria-label="Journal entry for bank row ${r.id}">${matches.length>1?option('','Choose a posting',true):''}${matches.map(l=>option(l.id,entryLabel(l),false)).join('')}</select> ${action('Match','match',r.id)}${several}` :
        action('Create entry','record',r.id)+several
      return `<tr><td>${dayLabel(r.day)}</td><td>${esc(r.memo)}${r.ref?'<small>'+esc(r.ref)+'</small>':''}</td><td>${control}</td><td>${dollars(r.cents)}</td></tr>`
    }).join('')
    const adjusted = BigInt(s.ending)+BigInt(d.deposits)+BigInt(d.payments)
    ref('bankBody').innerHTML = `<div class="metrics">
      ${metric(card()?'Statement balance owed':'Statement ending',balance(s.ending))}${metric(card()?'Cleared in Ledger':'Cleared ledger',balance(d.cleared))}
      ${metric(card()?'Owed in Ledger':'Book balance',balance(d.book))}${metric('Difference',balance(d.gap))}</div>
      ${d.rows.length?meterBar((d.rows.length-pending.length)/d.rows.length*100,'good'):''}
      <p>${s.finished?'Reconciled '+new Date(s.finished.replace(' ','T')+'Z').toLocaleDateString('en-US',{year:'numeric',month:'short',day:'numeric'}):pending.length+' of '+d.rows.length+' bank transactions unmatched'} · Opening ${dollars(balance(s.opening))} · Prior cleared ${dollars(balance(d.base))}</p>
      ${earlier.length?`<details ${s.opening!==d.base?'open':''}><summary>Opening items · ${earlier.length} earlier postings</summary>
      <p>Mark only items already cleared before ${dayLabel(s.start)}. Leave checks and deposits still in transit available for matching.</p>${ledgerRows(earlier)}</details>`:''}
      ${d.base!==s.opening?'<p role="alert">Prior cleared postings must equal the opening balance. Check earlier entries in the journal.</p>':''}
      <div class="bankBar"><h3>Statement transactions</h3>${!s.finished && pending.length?`<button type="button" class="primary" data-do="sort">Sort ${pending.length} transaction${pending.length>1?'s':''}</button>`:''}</div>
      ${bankRows?table(['Date','Description','Journal match','Amount'],bankRows,'slim'):'<p>No bank activity.</p>'}
      ${pending.length?'<p>Choose <b>Sort</b> to record transactions missing from Ledger, all at once. Match the ones that are. Use <b>Create entry</b> to split one between accounts.</p>':''}
      <h3>Outstanding ledger items · ${available.length}</h3>
      ${available.length?ledgerRows(available):'<p>No outstanding items.</p>'}
      <div class="metrics">${metric(card()?'Payments not on it yet':'Deposits in transit',d.deposits)}${metric(card()?'Charges not on it yet':'Outstanding payments',d.payments)}${metric(card()?'Adjusted balance owed':'Adjusted bank balance',balance(adjusted))}</div>
      <div class="bankBar">${!s.finished?`<button class="primary" data-do="finish" ${d.ready?'':'disabled'}>Finish reconciliation</button>${action('Discard draft','discard')}`:
        s.id===state.history[0].id?action('Reopen statement','reopen'):''}</div>`
  }

  // One bank line can cover several entries, such as checks deposited together or a card payout less its fee.
  function several(row) {
    const target=BigInt(row.cents), days=l=>Math.abs(Date.parse(l.day)-Date.parse(row.day))
    const other=l=>BigInt(l.cents)<0n!==target<0n
    const items=state.detail.ledger.filter(l=>!l.matched && !l.opening).sort((a,b)=>other(a)-other(b) || days(a)-days(b))
    const dialog=document.querySelector('#billingDialog'), current=root
    dialog.onclick=null
    dialog.innerHTML=`<div class="bar"><h2>Match several entries</h2><button type="button" id="shut" aria-label="Close">×</button></div>
      <form><p><b>${esc(row.memo)}</b> · ${dayLabel(row.day)} · ${dollars(target)}</p><p>Tick every entry this bank transaction covers.</p>
      <div class="pickList">${items.map(l=>`<label class="tick"><input type="checkbox" value="${l.id}"><span>#${l.id} · ${dayLabel(l.day)} · ${esc(l.memo)}</span><b>${dollars(l.cents)}</b></label>`).join('')}</div>
      <p class="billTotal" aria-live="polite"></p><p role="alert"></p><footer><button class="primary">Match</button></footer></form>`
    const form=dialog.querySelector('form'), save=form.querySelector('.primary')
    const chosen=()=>items.filter(l=>form.querySelector(`[value="${l.id}"]`).checked)
    const update=()=>{
      const total=chosen().reduce((n,l)=>n+BigInt(l.cents),0n)
      form.querySelector('.billTotal').textContent=`${dollars(total)} of ${dollars(target)}`+(total===target?'':` · Difference ${dollars(target-total)}`)
      save.disabled=total!==target || !chosen().length
    }
    form.onchange=update
    dialog.querySelector('#shut').onclick=()=>dialog.close()
    form.onsubmit=async event=>{
      event.preventDefault()
      dialog.inert=true
      try {
        await api('match',{row:row.id,entries:chosen().map(l=>l.id)})
        dialog.close()
        if (current===root && current.isConnected) await refresh()
      } catch(e) {
        form.querySelector('[role=alert]').textContent=e instanceof TypeError?'Save unconfirmed. Refresh before retrying.':e.message
      } finally {dialog.inert=false}
    }
    update()
    dialog.showModal()
    dialog.scrollTop=0
  }

  // Records many bank transactions at once. Each goes to an account, or pays an invoice or bill.
  async function sort() {
    const current=root, rows=await api('waiting'), token=crypto.randomUUID()
    if (current!==root || !current.isConnected) return
    const dialog=document.querySelector('#billingDialog')
    dialog.onclick=null
    const choices=r=>{
      const pays=r.documents.length?`<optgroup label="${BigInt(r.cents)>0n?'Unpaid invoices':'Unpaid bills'}">${r.documents.map(d=>
        option('d'+d.id,`${d.number} · ${d.party} · ${dollars(d.balance)}`,d.id===r.document)).join('')}</optgroup>`:''
      return option('','Skip for now',false)+pays+sortGroups(everyAccount,code,BigInt(r.cents)>0n,card()).map(([kind,list])=>
        `<optgroup label="${kind}">${list.map(a=>option(a.code,a.code+' · '+a.name,a.code===r.code)).join('')}</optgroup>`).join('')
    }
    dialog.innerHTML=`<div class="bar"><h2>Sort bank transactions</h2><button type="button" id="shut" aria-label="Close">×</button></div>
      <form><p>Choose what each one was for. If a deposit pays an invoice, choose the invoice, so the income isn't counted twice. For money moved between your own accounts, choose the other account.</p>
      <div>${rows.map(r=>`<div class="sortRow"><span>${esc(r.memo)}<small>${dayLabel(r.day)}<span class="hint">${r.posted?' · An entry for this amount is already in the journal. Match it instead if it\'s the same one.':
        r.code||r.document?' · Suggested':''}</span></small></span><b>${dollars(r.cents)}</b>
        <select aria-label="What ${esc(r.memo)} was for">${choices(r)}</select></div>`).join('')}</div>
      <p class="billTotal" aria-live="polite"></p><p role="alert"></p><footer><button class="primary"></button></footer></form>`
    const form=dialog.querySelector('form'), save=form.querySelector('.primary'), selects=[...form.querySelectorAll('select')]
    const touched=new Set()
    const update=()=>{
      const count=selects.filter(s=>s.value).length
      form.querySelector('.billTotal').textContent=`${count} of ${rows.length} chosen. The rest stay unmatched.`
      save.textContent=count===1?'Record 1 transaction':`Record ${count} transactions`
      save.disabled=!count
    }
    form.onchange=event=>{
      const n=selects.indexOf(event.target), {who,cents}=rows[n], value=event.target.value
      touched.add(n)
      form.querySelectorAll('.hint')[n].textContent=''
      // The same choice fits others from the same place, unless the person has already chosen for them.
      if (who && value && value[0]!=='d') rows.forEach((r,i)=>{
        if (touched.has(i) || r.posted || r.who!==who || BigInt(r.cents)>0n!==BigInt(cents)>0n) return
        selects[i].value=value
        form.querySelectorAll('.hint')[i].textContent=' · Same as another you chose'
      })
      update()
    }
    dialog.querySelector('#shut').onclick=()=>dialog.close()
    form.onsubmit=async event=>{
      event.preventDefault()
      const items=selects.flatMap((s,i)=>!s.value?[]:[{row:rows[i].id,...(s.value[0]==='d'?{document:Number(s.value.slice(1))}:{code:s.value})}])
      dialog.inert=true
      try {
        await api('sort',{items,request_id:token})
        dialog.close()
        await load()
      } catch(e) {
        form.querySelector('[role=alert]').textContent=e instanceof TypeError?'Save unconfirmed. Refresh before retrying.':e.message
      } finally {dialog.inert=false}
    }
    update()
    if (!dialog.open) dialog.showModal()
    dialog.scrollTop=0
  }

  async function handle(button) {
    const {do:task,key} = button.dataset
    if (task==='record') return record(code,state.detail.rows.find(r=>r.id===Number(key)))
    if (task==='several') return several(state.detail.rows.find(r=>r.id===Number(key)))
    if (task==='sort') return sort()
    if (task==='new') return begin()
    if (task==='cancel') return refresh()
    const args={}
    if (task==='import') {
      if (!draft) throw Error('Preview the statement first.')
      Object.assign(args,draft,{keep:!!ref('keep')?.checked})
    }
    if (task==='match' || task==='undo') args.row=Number(key)
    if (task==='match') {
      args.entry=Number(ref('pick'+key).value)
      if (!args.entry) throw Error('Choose the correct posting first.')
    }
    if (task==='opening') args.entry=Number(key)
    const messages={
      discard:'Remove this draft, its bank rows and matches? Journal entries will remain.',
      finish:'Confirm all outstanding items are timing differences. Finishing blocks new postings to this account through the statement end date.',
      reopen:'Reopen this statement for changes and allow postings to this period?'
    }
    if (messages[task] && !confirm(messages[task])) return
    const active=root
    active.inert=true
    try {
      await api(task,args)
      if (active===root && active.isConnected) {
        if (task==='import' || task==='discard') id=null
        draft=null
        await refresh()
      }
    } finally {active.inert=false}
  }

  return {show(view,all) {
    everyAccount=all
    accounts=all.filter(a=>a.kind==='Asset' || (a.kind==='Liability' && !['2000','2200'].includes(a.code)))
    if (!code) code=accounts.find(a=>a.role==='Cash')?.code || accounts[0]?.code
    root=document.createElement('div')
    root.className='bank'
    root.innerHTML='<p id="bankError">Loading statements…</p>'
    view.replaceChildren(root)
    root.onclick=e=>{
      const button=e.target.closest('[data-do]')
      if (button) handle(button).catch(error)
    }
    refresh().catch(error)
  }}
}
