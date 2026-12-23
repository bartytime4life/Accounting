function createBillingPanel({escapeText:esc,money,decimal,table,load,exportReport,showEntry}) {
  const dialog=document.querySelector('#billingDialog')
  const el=id=>document.getElementById(id)
  const option=(v,text)=>`<option value="${v}">${esc(text)}</option>`
  const accountOptions=list=>list.map(a=>option(a.code,a.code+' · '+a.name)).join('')
  const signed=n=>n<0n?'−'+money(-n):money(n)
  const dateString=d=>new Date(d-d.getTimezoneOffset()*60000).toISOString().slice(0,10)
  const journal=(id,label)=>`<button type="button" class="link" data-entry="${id}">${esc(label)}</button>`

  const views = {}
  return function display(view,books,kind) {
    const invoice=kind==='invoice', party=invoice?'Customer':'Vendor'
    const title=invoice?'Invoice':'Bill', control=invoice?'1100':'2000'
    const state=views[kind] ??= {section:'records',activity:'Active'}
    const contacts=books.contacts.filter(c=>c.kind===kind)
    const today=dateString(new Date())
    const cash=books.accounts.filter(a=>a.kind==='Asset' && a.role==='Cash' && a.code!=='1100')
    const categories=books.accounts.filter(a=>invoice?a.kind==='Revenue':
      a.kind==='Expense'||(a.kind==='Asset' && a.role!=='Cash' && a.code!=='1100'))
    const accountName=code=>esc(books.accounts.find(a=>a.code===code).name)
    const docs=books.documents.filter(d=>d.kind===kind).map(d=>{
      const paid=d.payments.reduce((n,p)=>n+BigInt(p.cents),0n)
      const balance=BigInt(d.total)-paid
      const late=balance>0n && d.due<today
      const status=!balance?'Paid':late?'Overdue':paid?'Partial':'Open'
      return {...d,paid,balance,status,late}
    })
    const sum=items=>items.reduce((n,d)=>n+d.balance,0n)
    const open=docs.filter(d=>d.balance>0n)
    const overdue=open.filter(d=>d.late)
    const ledger=BigInt(books.accounts.find(a=>a.code===control).balance)*(invoice?1n:-1n)
    const difference=ledger-sum(open)
    const root=document.createElement('div')
    root.className='billing'
    view.replaceChildren(root)
    root.innerHTML=`<div class="billingTabs">
      <button data-section="records">${title} list</button>
      <button data-section="contacts">${party}s</button>
      <button data-section="aging">${invoice?'A/R':'A/P'} aging</button>
      </div><div id="billingBody"></div>`
    const body=el('billingBody')
    function show() {
      root.querySelectorAll('[data-section]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.section===state.section))
      if (state.section==='contacts') directory()
      else if (state.section==='aging') aging()
      else records()
    }
    function records() {
      body.innerHTML=`<div class="billTop"><h2>${invoice?'Accounts receivable':'Accounts payable'}</h2>
        <button class="primary" id="newDoc">+ New ${kind}</button></div>
        <div class="metrics"><div><span>Outstanding · ${open.length}</span><b>${money(sum(open))}</b></div>
        <div><span>Overdue · ${overdue.length}</span><b>${money(sum(overdue))}</b></div>
        <div><span>${invoice?'Received':'Paid'} · All dates</span><b>${money(docs.reduce((n,d)=>n+d.paid,0n))}</b></div></div>
        ${difference?`<p class="warning">Account ${control} differs from tracked balances by ${signed(difference)}. Review manual postings and link any existing payments.</p>`:''}
        <div class="billFilters"><input type="search" aria-label="Search ${kind}s" placeholder="Search number or ${party.toLowerCase()}" id="docSearch">
        <select id="docFilter" aria-label="Payment status">${['All','Unpaid','Overdue','Partial','Paid'].map(s=>option(s,s)).join('')}</select>
        <span>All dates · USD</span></div><div id="docList"></div>`
      function list() {
        const q=el('docSearch').value.toLowerCase().trim(), filter=el('docFilter').value
        const visible=docs.filter(d=>(d.number+' '+d.party+' '+contacts.find(c=>c.id===d.contact_id)?.name).toLowerCase().includes(q) &&
          (filter==='All' || (filter==='Unpaid' && d.balance) || (filter==='Partial' && d.paid && d.balance) || d.status===filter))
        const rows=visible.map(d=>`<tr><td><button class="link" data-detail="${d.id}">${esc(d.number)}</button></td>
          <td>${esc(d.party)}<small>Issued ${d.day}</small></td><td>${d.due}</td>
          <td><span class="${d.status}">${d.status}</span></td><td>${money(BigInt(d.total))}</td>
          <td>${money(d.paid)}</td><td><b>${money(d.balance)}</b></td>
          <td>${d.balance?`<button data-pay="${d.id}">${invoice?'Receive':'Record payment'}</button>`:`<button data-detail="${d.id}">View</button>`}</td></tr>`).join('')
        el('docList').innerHTML=rows?table([title,party,'Due','Status','Total',invoice?'Received':'Paid','Balance',''],rows):
          `<p class="empty">${docs.length?'No matching records.':'No '+kind+'s yet. Create one to start tracking payments.'}</p>`
      }
      el('docSearch').oninput=el('docFilter').onchange=list
      el('newDoc').onclick=newDoc
      list()

    }

    function editContact(c={}) {
      panel(c.id?'Edit '+party.toLowerCase():'New '+party.toLowerCase(),`<div class="docFields">
        <label>${party} name<input name="name" maxlength="100" required value="${esc(c.name||'')}"></label>
        <label>Payment terms in days<input name="terms" type="number" min="0" max="3650" placeholder="Enter dates manually" value="${c.terms??''}"></label>
        <label>Email<input type="email" name="email" maxlength="254" value="${esc(c.email||'')}"></label>
        <label>Phone<input type="tel" name="phone" maxlength="50" value="${esc(c.phone||'')}"></label></div>
        <label>Address<textarea name="address" maxlength="500" rows="3">${esc(c.address||'')}</textarea></label>
        <small>Terms fill the due date on new documents. Changes preserve posted records.</small>`,
        'Save '+party.toLowerCase(),fields=>['/contacts',{kind,id:c.id,...fields}])
    }

    function contactHistory(c) {
      const rows=docs.filter(d=>d.contact_id===c.id).map(d=>`<tr>
        <td><button type="button" class="link" data-detail="${d.id}">${esc(d.number)}</button></td>
        <td>${d.due}</td><td>${d.status}</td><td>${money(BigInt(d.total))}</td>
        <td>${money(d.paid)}</td><td>${money(d.balance)}</td></tr>`).join('')
      panel(c.name,`<p class="contactAddress">${esc([c.email,c.phone,c.address].filter(Boolean).join('\n'))}</p>
        <p>${c.terms===null?'No default terms':'Payment due in '+c.terms+' days'} · ${c.archived?'Archived':'Active'}</p>
        ${rows?table([title,'Due','Status','Total','Paid','Balance'],rows):'<p>No documents yet.</p>'}
        <footer><button type="button" data-edit="${c.id}">Edit</button>
        <button type="button" data-archive="${c.id}">${c.archived?'Restore':'Archive'}</button></footer>`)
    }

    function directory() {
      body.innerHTML=`<div class="billTop"><h2>${party}s</h2>
        <button class="primary" id="newContact">+ New ${party.toLowerCase()}</button></div>
        <div class="billFilters"><input type="search" aria-label="Search contacts" id="contactSearch" placeholder="Search name, email or phone">
        <select id="activity" aria-label="Contact status"><option>Active</option><option>Archived</option><option>All</option></select>
        <span>Balances · All dates</span></div><div id="contacts"></div>`
      el('activity').value=state.activity
      function refresh() {
        state.activity=el('activity').value
        const q=el('contactSearch').value.toLowerCase().trim()
        const rows=contacts.filter(c=>(state.activity==='All'||state.activity===(c.archived?'Archived':'Active')) &&
          [c.name,c.email,c.phone].join(' ').toLowerCase().includes(q)).map(c=>{
          const items=docs.filter(d=>d.contact_id===c.id)
          return `<tr><td><button class="link" data-contact="${c.id}">${esc(c.name)}</button>${c.archived?'<small>Archived</small>':''}</td>
            <td>${esc(c.email)}<small>${esc(c.phone)}</small></td><td>${c.terms===null?'—':c.terms+' days'}</td>
            <td>${items.length}</td><td>${money(sum(items.filter(d=>d.late)))}</td><td>${money(sum(items))}</td>
            <td><button data-edit="${c.id}">Edit</button></td></tr>`
        }).join('')
        el('contacts').innerHTML=rows?table([party,'Contact','Terms',title+'s','Overdue','Outstanding',''],rows):
          `<p class="empty">No ${party.toLowerCase()}s to show.</p>`
      }
      el('newContact').onclick=()=>editContact()
      el('activity').onchange=el('contactSearch').oninput=refresh
      refresh()
    }

    function aging() {
      body.innerHTML=`<div class="billTop"><h2>${invoice?'Accounts receivable':'Accounts payable'} aging</h2>
        <div class="actions"><button id="agingPDF">↓ PDF</button><button id="agingCSV">↓ CSV</button></div></div>
        <div class="billFilters"><label>As of<input type="date" id="agingDate" required max="9999-12-31" value="${state.date||today}"></label>
        <button id="ageToday">Today</button><button id="ageMonth">Last month end</button>
        <span>USD · Days past due</span></div><div id="agingReport"></div>`
      function refresh() {
        const date=el('agingDate')
        const target=el('agingReport')
        el('agingPDF').disabled=el('agingCSV').disabled=!date.validity.valid
        if (!date.validity.valid) {
          target.innerHTML='<p role="alert">Choose a valid reporting date.</p>'
          return
        }
        state.date=date.value
        const snapshot=agingReport(books,kind,state.date)
        const {groups,buckets,totals,balance,difference,code,ledger}=snapshot
        const cells=values=>values.map(v=>`<td>${v?money(v):'—'}</td>`).join('')
        const rows=groups.map(g=>`<tr><td><button class="link" data-group="${g.contact.id}">${esc(g.contact.name)}</button>
          <small>${g.items.length} open</small></td>${cells(g.amounts)}<td>${money(g.balance)}</td></tr>`).join('')
        const totalRow=`<tr class="total"><td>Total</td>${cells(totals)}<td>${money(balance)}</td></tr>`
        target.innerHTML=`<div class="metrics"><div><span>Outstanding</span><b>${money(balance)}</b></div>
          <div><span>Current</span><b>${money(totals[0])}</b></div><div><span>Past due</span><b>${money(balance-totals[0])}</b></div></div>
          ${!groups.length?'<p>No open items on this date.</p>':''}
          ${table([party,...buckets,'Total'],rows+totalRow)}
          <p class="${difference?'warning':''}">Account ${code} · ${signed(ledger)} · Difference ${signed(difference)}.
          ${difference?'Review unlinked payments and manual postings.':'Balances agree.'}</p>
          <small>Current includes items due on the selected date. Select a name to review individual balances.</small>`
        target.onclick=e=>{
          const id=Number(e.target.closest('[data-group]')?.dataset.group)
          if (!id) return
          const g=groups.find(g=>g.contact.id===id)
          const detail=g.items.map(d=>`<tr><td>${journal(d.id,d.number)}</td><td>${d.due}</td>
            <td>${d.days||'Current'}</td><td>${money(BigInt(d.total))}</td><td>${money(d.paid)}</td><td>${money(d.balance)}</td></tr>`).join('')
          panel(g.contact.name,`<p>As of ${snapshot.asOf} · Select a number to see its journal entry.</p>
            ${table([title,'Due','Days late','Original','Paid','Balance'],detail)}
            <p class="billTotal">Outstanding ${money(g.balance)}</p>`)
        }
        for (const format of ['csv','pdf']) {
          el('aging'+format.toUpperCase()).onclick=()=>exportReport(format,agingExport(snapshot,format,decimal),{end:snapshot.asOf})
        }
      }
      el('agingDate').onchange=refresh
      el('ageToday').onclick=()=>{el('agingDate').value=today;refresh()}
      el('ageMonth').onclick=()=>{
        const now=new Date()
        el('agingDate').value=dateString(new Date(now.getFullYear(),now.getMonth(),0))
        refresh()
      }
      refresh()
    }
    function panel(heading,body,submit,send) {
      dialog.innerHTML=`<div class="bar"><h2>${esc(heading)}</h2><button type="button" id="dismissBill" aria-label="Close">×</button></div>
        <form id="billForm">${body}<p role="alert" id="billError"></p>
        ${submit?`<footer><button class="primary" id="saveBill">${submit}</button></footer>`:''}</form>`
      el('dismissBill').onclick=()=>dialog.close()
      if (!dialog.open) dialog.showModal()
      dialog.scrollTop=0
      const token=crypto.randomUUID()
      el('billForm').onsubmit=async e=>{
        e.preventDefault()
        if (!send) return
        const button=el('saveBill')
        button.disabled=true
        dialog.inert=true
        try {
          const [url,data]=send(Object.fromEntries(new FormData(e.target)))
          const response=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({...data,request_id:token})})
          if (!response.ok) throw Error(await response.json())
          dialog.close()
          await load()
        } catch(err) {
          el('billError').textContent=err instanceof TypeError?'Save unconfirmed. Refresh before retrying.':err.message
        } finally {button.disabled=false;dialog.inert=false}
      }
    }

    function newDoc() {
      const parties=contacts.filter(c=>!c.archived).map(c=>c.name)
      panel('New '+kind,`<div class="docFields">
        <label>${party}<input name="party" maxlength="100" required list="parties"></label>
        <datalist id="parties">${parties.map(p=>`<option value="${esc(p)}"></option>`).join('')}</datalist>
        <label>${title} number<input name="number" maxlength="40" required></label>
        <label>Issue date<input type="date" name="date" value="${today}" required></label>
        <label>Due date<input type="date" name="due" required></label></div>
        <div id="items"></div><button type="button" id="addItem">+ Add item</button>
        <p class="billTotal" id="billTotal" aria-live="polite"></p>
        <small>Posting updates ${invoice?'receivables and revenue':'payables and the selected accounts'} immediately. Posted items cannot be edited.</small>`,
      'Post '+kind,fields=>['/documents',{kind,...fields,items:[...el('items').children].map(row=>({
        description:row.querySelector('input').value,code:row.querySelector('select').value,
        quantity:row.querySelector('.qty').value,price:row.querySelector('.price').value.trim()
      }))}])
      const fields=el('billForm').elements
      let suggested=''
      function suggestDue() {
        const c=contacts.find(c=>c.name.toLowerCase()===fields.party.value.trim().toLowerCase())
        if (fields.due.value && fields.due.value!==suggested) return
        let due=''
        if (c && c.terms!==null && fields.date.value) {
          const day=new Date(fields.date.value+'T00:00:00Z')
          day.setUTCDate(day.getUTCDate()+c.terms)
          if (day.getUTCFullYear()<=9999) due=day.toISOString().slice(0,10)
        }
        fields.due.value=suggested=due
      }
      fields.party.oninput=fields.date.onchange=suggestDue
      function update() {
        let total=0n
        for (const row of el('items').children) {
          const q=row.querySelector('.qty').value,raw=row.querySelector('.price').value.trim()
          if (!/^[1-9][0-9]{0,5}$/.test(q) || !/^\d{1,10}(\.\d{1,2})?$/.test(raw)) {
            el('billTotal').textContent='Enter a whole quantity and a unit price for each item.'
            return
          }
          const [a,b='']=raw.split('.')
          total+=BigInt(q)*BigInt(a+b.padEnd(2,'0'))
        }
        el('billTotal').textContent='Total '+money(total)
      }
      function add() {
        const row=document.createElement('div')
        row.className='docItem'
        row.innerHTML=`<label>Description<input required maxlength="200"></label>
          <label>Account<select required><option value="">Select account</option>${accountOptions(categories)}</select></label>
          <label>Quantity<input class="qty" required value="1" inputmode="numeric" maxlength="6"></label>
          <label>Unit price<input class="price" required placeholder="0.00" inputmode="decimal" maxlength="13"></label>
          <button type="button" aria-label="Remove item">×</button>`
        row.lastElementChild.onclick=()=>{
          if (el('items').childElementCount>1) row.remove()
          update()
        }
        el('items').append(row)
        update()
      }
      el('items').oninput=update
      el('addItem').onclick=add
      add()
    }

    function details(d) {
      const rows=d.items.map(i=>`<tr><td>${esc(i.description)}<small>${accountName(i.code)}</small></td>
        <td>${i.quantity}</td><td>${money(BigInt(i.price))}</td><td>${money(BigInt(i.price)*BigInt(i.quantity))}</td></tr>`).join('')
      const payments=d.payments.map(p=>`<tr><td>${p.day}</td><td>${accountName(p.code)}<small>${esc(p.reference||'')}</small></td>
        <td>${journal(p.id,'#'+p.id)}</td><td>${money(BigInt(p.cents))}</td></tr>`).join('')
      panel(title+' '+d.number,`<p><b>${esc(d.party)}</b> · ${d.status}</p>
        <p>Issued ${d.day} · Due ${d.due} · ${journal(d.id,'Journal #'+d.id)}</p>
        ${table(['Description','Qty','Unit price','Amount'],rows)}
        <p class="billTotal">Total ${money(BigInt(d.total))} · Paid ${money(d.paid)} · Balance ${money(d.balance)}</p>
        <h3>Payment history</h3>${payments?table(['Date','Account / reference','Journal','Amount'],payments):'<p>No payments recorded.</p>'}
        ${d.balance?`<button class="primary" type="button" data-pay="${d.id}">Record payment</button>`:''}`)
    }

    function payment(d) {
      const used=new Set(books.documents.flatMap(x=>[x.id,...x.payments.map(p=>p.id)]))
      const eligible=books.entries.filter(e=>{
        if (used.has(e.id) || e.day<d.day || e.day>today || e.lines.length!==2) return false
        const line=e.lines.find(l=>l.code===control)
        if (!line || !e.lines.some(l=>cash.some(a=>a.code===l.code))) return false
        const value=BigInt(line.cents)*(invoice?-1n:1n)
        return value>0n && value<=d.balance
      })
      panel(invoice?'Record receipt':'Record bill payment',`<p>${title} ${esc(d.number)} · ${esc(d.party)}</p>
        <p class="billTotal">Balance due ${money(d.balance)}</p>
        <label>Payment source<select name="existing" id="existing">
        <option value="">Post a new payment</option>${eligible.map(e=>option(e.id,
          '#'+e.id+' · '+e.day+' · '+money(BigInt(e.lines.find(l=>l.code===control).cents)*(invoice?-1n:1n))+' · '+e.memo)).join('')}</select></label>
        <fieldset id="paymentFields"><label>${invoice?'Deposit to':'Paid from'}<select name="code" required><option value="">Choose cash account</option>${accountOptions(cash)}</select></label>
        <div class="docFields"><label>Payment date<input type="date" name="date" min="${d.day}" max="${today}" required value="${today}"></label>
        <label>Payment amount<input name="amount" required inputmode="decimal" value="${decimal(d.balance)}"></label></div></fieldset>
        <label>Reference (optional)<input name="reference" maxlength="80"></label>
        <p>${eligible.length} eligible existing postings. Select one above if already entered. This records a payment in Ledger only. No money moves.</p>`,
      'Record payment',({existing,...fields})=>['/payments',{document:d.id,...fields,...(existing?{existing:Number(existing)}:{})}])
      el('existing').onchange=e=>{
        const link=!!e.target.value
        el('paymentFields').disabled=el('paymentFields').hidden=link
        el('saveBill').textContent=link?'Link payment':'Record payment'
      }
    }
    show()
    root.onclick=dialog.onclick=e=>{
      const b=e.target.closest('button')
      if (!b) return
      const {detail,pay,entry,section,edit,contact,archive}=b.dataset
      if (section) {
        state.section=section
        show()
        return
      }
      if (edit || contact || archive) {
        const c=contacts.find(c=>c.id===Number(edit||contact||archive))
        if (contact) return contactHistory(c)
        if (edit) return editContact(c)
        const action=c.archived?'Restore':'Archive'
        return panel(action+' '+c.name,'<p>Existing documents, payments and aging balances remain available.</p>',
          action,()=>['/contacts',{kind,id:c.id,archived:!c.archived}])
      }
      if (entry && dialog.contains(b)) {
        dialog.close()
        showEntry(entry)
      }
      if (detail) details(docs.find(d=>d.id===Number(detail)))
      if (pay) payment(docs.find(d=>d.id===Number(pay)))
    }
  }
}
