// How late money is. Each group ends at this many days late. The server has the same list for statements.
const ages=[['Not due yet',0],['1–30 days late',30],['31–60 days late',60],['61–90 days late',90],['Over 90 days late',Infinity]]

// What each customer or vendor still owes or is owed, largest first.
function ageBalances(docs,today) {
  const groups=new Map()
  for (const d of docs) {
    if (d.balance<=0n) continue
    const late=(Date.parse(d.due)-Date.parse(today))/-864e5
    if (!groups.has(d.contact)) groups.set(d.contact,{contact:d.contact,amounts:ages.map(()=>0n),total:0n})
    const group=groups.get(d.contact)
    group.amounts[ages.findIndex(([,end])=>late<=end)]+=d.balance
    group.total+=d.balance
  }
  return [...groups.values()].sort((a,b)=>a.total<b.total?1:a.total>b.total?-1:0)
}

// Everyone's balances together, by how late they are, and as a bar with its legend.
const ageTotals=groups=>ages.map((_,i)=>groups.reduce((n,g)=>n+g.amounts[i],0n))
const ageBar=(amounts,scale)=>splitBar(amounts.map((value,i)=>({value,color:'age'+i})),scale)
const ageLegend=(amounts,labels,money)=>`<ul class="legend">${amounts.map((n,i)=>n>0n?`<li><i class="key age${i}"></i><span>${labels[i]}</span><b>${money(n)}</b></li>`:'').join('')}</ul>`

// What was paid, less refunds, what was credited, and what is still owed.
function documentSums(d) {
  const sum=(list,key)=>list.reduce((n,x)=>n+BigInt(x[key]),0n)
  const paid=sum(d.payments,'cents')-sum(d.credits,'refund'), credited=sum(d.credits,'cents')
  return {paid,credited,balance:d.void_entry?0n:BigInt(d.total)-paid-credited}
}

// Tax to credit for this much more of the taxable amount. Crediting everything credits all the tax, as on the server.
function creditTax(d,taxable) {
  if (!d.tax_rate) return 0n
  const base=d.items.filter(i=>i.taxable).reduce((n,i)=>n+itemAmount(i),0n)
  const past=key=>d.credits.reduce((n,c)=>n+BigInt(c[key]),0n)
  const rest=(base-past('taxable')-taxable)*BigInt(d.tax_rate)
  return BigInt(d.tax)-past('tax')-(rest+500000n)/1000000n
}

// Cents from a typed amount, or null when it isn't one.
function parseCents(raw) {
  const [,whole,part='']=/^(\d{1,10})(?:\.(\d{1,2}))?$/.exec(raw.trim())||[]
  return whole===undefined?null:BigInt(whole+part.padEnd(2,'0'))
}

// Splits a payment over unpaid items in the order given. Returns the amount for each.
function spreadPayment(docs,value) {
  return docs.map(d=>{
    const part=d.balance<value?d.balance:value
    value-=part
    return part
  })
}
// What was billed before, newest first, to fill in the account and price when it's typed again.
function pastItems(books,kind,codes) {
  const found=new Map(), key=text=>text.trim().toLowerCase()
  const docs=books.documents.filter(d=>d.kind===kind && !d.void_entry && !d.opening).sort((a,b)=>b.id-a.id)
  for (const i of docs.flatMap(d=>d.items.map(i=>({...i,taxable:!d.tax_rate || !!i.taxable})))) if (!found.has(key(i.description)) && codes.has(i.code)) found.set(key(i.description),i)
  return found
}

function creditLimit(left,price,returned) {
  if (!returned) return left
  const value=BigInt(price)*BigInt(returned)
  return value<left?value:left
}

// Ordinary credits reduce an item's value without settling any returned units.
// Payments do not reduce that value, since a paid invoice can require a refund.
function creditAmounts(d,returned) {
  const left=d.items.map(itemAmount)
  for (const c of d.credits) for (const i of c.items) left[i.item]-=BigInt(i.cents)
  if (!returned) return left
  const amounts=d.items.map(()=>0n)
  for (const {item,quantity} of returned.items) amounts[item]=creditLimit(left[item],d.items[item].price,quantity)
  return amounts
}

// The same suggestion applies on opening the form and after reselecting a line.
function bindCreditRow({tick,box},suggested,returned,update) {
  tick.onchange=()=>{box.value=tick.checked?suggested:'';update()}
  box.oninput=()=>{tick.checked=!!box.value.trim();update()}
  if (returned) {
    tick.checked=true
    box.value=suggested
  }
}
if (typeof module!=='undefined') module.exports={pastItems,ageBalances,ageTotals,parseCents,spreadPayment,documentSums,creditTax,creditLimit,creditAmounts,bindCreditRow}

function createBillingPanel({exportReport,escapeText:esc,money,decimal,table,load,showEntry}) {
  const dialog=document.querySelector('#billingDialog')
  const el=id=>document.getElementById(id)
  const option=(v,text)=>`<option value="${v}">${esc(text)}</option>`
  const accountOptions=list=>list.map(a=>option(a.code,a.code+' · '+a.name)).join('')
  const signed=n=>n<0n?'−'+money(-n):money(n)
  const dateString=d=>new Date(d-d.getTimezoneOffset()*60000).toISOString().slice(0,10)
  const {role,company='',orders:ordering,shipments:shipping}=document.documentElement.dataset, readOnly=role==='accountant'
  let reopen=null // An invoice or bill to show again once its files have changed.
  let tab=0 // Which view is showing: all items, balances, estimates, orders or shipments.
  let shared=null // Orders or shipments from the other apps, once read for the books being shown.
  const journal=(id,label)=>`<button type="button" class="link" data-entry="${id}">${esc(label)}</button>`

  return function display(view,books,kind) {
    const invoice=kind==='invoice', party=invoice?'Customer':'Vendor'
    const title=invoice?'Invoice':'Bill', control=invoice?'1100':'2000'
    const today=dateString(new Date())
    const cash=books.accounts.filter(a=>a.kind==='Asset' && a.role==='Cash' && a.code!=='1100')
    const cards=books.accounts.filter(a=>!invoice && a.kind==='Liability' && !['2000','2200'].includes(a.code))
    const contacts=books.contacts.filter(c=>c.kind===party.toLowerCase())
    const rates=books.tax_rates.filter(r=>r.active)
    const categories=books.accounts.filter(a=>invoice?a.kind==='Revenue':
      a.kind==='Expense'||(a.kind==='Asset' && a.role!=='Cash' && a.code!=='1100'))
    const accountName=code=>esc(books.accounts.find(a=>a.code===code).name)
    const filesOf=id=>books.receipts.filter(f=>f.document===id)
    const names=new Map(books.contacts.map(c=>[c.id,c.name]))
    const mail=!readOnly && document.documentElement.dataset.mail
    const sentOn=e=>new Date(e.sent.replace(' ','T')+'Z').toLocaleDateString('en-US',{year:'numeric',month:'short',day:'numeric'})
    const emailed=(kind,item)=>{
      const last=books.emails.findLast(e=>e.kind===kind && e.item===item)
      return last?`<small>Emailed ${sentOn(last)}</small>`:''
    }
    const docs=books.documents.filter(d=>d.kind===kind).map(d=>{
      const {paid,credited,balance}=documentSums(d)
      const late=balance>0n && d.due<today
      const status=d.void_entry?'Void':credited===BigInt(d.total)?'Credited':!balance?'Paid':late?'Overdue':paid?'Partial':'Open'
      return {...d,paid,credited,balance,status,late}
    })
    const wholes=new Map() // One payment can cover several items, so add up its parts.
    for (const p of docs.flatMap(d=>d.payments)) wholes.set(p.id,(wholes.get(p.id)||0n)+BigInt(p.cents))
    const sum=items=>items.reduce((n,d)=>n+d.balance,0n)
    const open=docs.filter(d=>d.balance>0n)
    const overdue=open.filter(d=>d.late)
    const ledger=BigInt(books.accounts.find(a=>a.code===control).balance)*(invoice?1n:-1n)
    const difference=ledger-sum(open)
    const owing=ageTotals(ageBalances(open,today))
    const repeating=createRepeating({escapeText:esc,money,table,panel,books,today,kind})
    const views=invoice?{0:'All invoices',1:'Who owes you',2:'Estimates',...(shipping?{4:'Shipments'}:{})}:{0:'All bills',1:'Who you owe',...(ordering?{3:'Orders'}:{})}
    views[5]=invoice?'A/R aging':'A/P aging'
    if (!(tab in views)) tab=0
    shared=null
    // What each unpaid bill for an order is still waiting for: a list, or null when Ledger can't tell.
    const fromOrder=new Set(ordering && !invoice?books.bill_orders.map(o=>o.document):[])
    const asked=open.some(d=>fromOrder.has(d.id))?readOrders().catch(()=>null):Promise.resolve()
    let held=new Map()
    const checked=asked.then(found=>{
      if (found!==undefined) held=new Map(open.filter(d=>fromOrder.has(d.id) && (!found || found.waiting[d.id])).map(d=>[d.id,found && found.waiting[d.id]]))
      if (held.size && !tab && root.isConnected) list()
    })
    const root=document.createElement('div')
    root.className='billing'
    view.replaceChildren(root)
    root.innerHTML=`<div class="billTop"><h2>${invoice?'Accounts receivable':'Accounts payable'}</h2>
      <div class="actions">${readOnly?'':`<button id="repeating">Repeating${repeating.count?' · '+repeating.count:''}</button>`}${invoice && !readOnly?`<button id="letterhead">Business details</button>`:''}<button class="primary" id="newDoc">+ New ${kind}</button></div></div>
      <div class="metrics"><div><span>Outstanding · ${open.length}</span><b>${money(sum(open))}</b></div>
      <div><span>Overdue · ${overdue.length}</span><b>${money(sum(overdue))}</b></div>
      <div><span>${invoice?'Received':'Paid'} · All dates</span><b>${money(docs.reduce((n,d)=>n+d.paid,0n))}</b></div></div>
      ${open.length?`<div class="howLate">${ageBar(owing)}${ageLegend(owing,ages.map(([label])=>label),money)}</div>`:''}
      ${difference?`<p class="warning">Account ${control} differs from tracked balances by ${signed(difference)}. Review manual postings and link any existing payments.</p>`:''}
      ${!readOnly && repeating.ready.length?`<p class="readyNote"><span>${repeating.ready.length===1?`1 repeating ${kind} is`:`${repeating.ready.length} repeating ${kind}s are`} ready to post.</span><button id="reviewReady">Review</button></p>`:''}
      <div class="actions" id="docViews">${Object.entries(views).map(([i,label])=>
        `<button data-view="${i}" aria-pressed="${Number(i)===tab}">${label}</button>`).join('')}</div>
      <div class="billFilters" id="docFilters"><input type="search" aria-label="Search ${kind}s" placeholder="Search number or ${party.toLowerCase()}" id="docSearch">
      <select id="docFilter" aria-label="Payment status">${['All','Unpaid','Overdue','Partial','Paid','Credited','Void',...(ordering && !invoice?['Awaiting delivery']:[])].map(s=>option(s,s)).join('')}</select>
      <span>All dates · USD</span></div>
      <div class="billFilters" id="orderFilters" hidden><input type="search" aria-label="Search orders" placeholder="Search order or vendor" id="orderSearch">
      <select id="orderFilter" aria-label="Order status">${['Not billed','To bill','Awaiting delivery','Billed early','Billed','All'].map(s=>option(s,s)).join('')}</select>
      <span>From Purchasing Manager</span></div>
      <div class="billFilters" id="shipmentFilters" hidden><input type="search" aria-label="Search shipments" placeholder="Search shipment or customer" id="shipmentSearch">
      <select id="shipmentFilter" aria-label="Shipment status">${['Open','To invoice','Partly invoiced','To credit','Check returns','Invoiced','Returned','Closed','Cancelled','All'].map(s=>option(s,s)).join('')}</select>
      <span>From Shipping &amp; Receiving</span></div><div id="docList"></div>`
    function aging() {
      el('docList').innerHTML=`<div class="billFilters"><label>As of <input type="date" required id="agingDate" value="${today}"></label>
        <button id="agingPDF">↓ PDF</button><button id="agingCSV">↓ CSV</button></div>
        <div id="agingResults"></div>`
      const date=el('agingDate'), results=el('agingResults')
      function update() {
        const valid=date.validity.valid && /^\d{4}-\d\d-\d\d$/.test(date.value)
        el('agingPDF').disabled=el('agingCSV').disabled=!valid
        if (!valid) {
          results.textContent='Choose a valid reporting date.'
          return
        }
        const r=agingReport(books,kind,date.value)
        for (const format of ['pdf','csv']) {
          el('aging'+format.toUpperCase()).onclick=()=>exportReport(format,agingExport(r,format,decimal),{end:r.asOf})
        }
        const cells=amounts=>amounts.map((n,i)=>`<td data-label="${r.buckets[i]}"${n?'':' class="none"'}>${n?signed(n):'–'}</td>`).join('')
        const most=r.groups.reduce((n,g)=>g.balance>n?g.balance:n,1n)
        const rows=r.groups.map(g=>`<tr><td><details><summary>${esc(g.contact.name)}${ageBar(g.amounts,Number(g.balance)/Number(most))}</summary>
          ${g.items.map(d=>`<p>${esc(d.number)} · Due ${dayLabel(d.due)} · ${signed(d.balance)}</p>`).join('')}
          </details></td>${cells(g.amounts)}<td class="main"><b>${signed(g.balance)}</b></td></tr>`).join('')
        results.innerHTML=`<p>Days past due · ${dayLabel(r.asOf)} · USD</p><div class="ages">${table([party,...r.buckets,'Outstanding'],
          rows+`<tr class="sum"><td>Total</td>${cells(r.totals)}<td class="main"><b>${signed(r.balance)}</b></td></tr>`,'cards')}</div>
          <p class="${r.difference?'warning':''}">Account ${r.code} · ${signed(r.ledger)} · Difference ${signed(r.difference)}</p>`
      }
      date.oninput=update
      update()
    }
    function balances() {
      const groups=ageBalances(docs,today)
      const cells=(amounts,total)=>amounts.map((n,i)=>`<td data-label="${ages[i][0]}" class="${n?i?'late':'':'none'}">${n?money(n):'–'}</td>`).join('')+`<td class="main"><b>${money(total)}</b></td>`
      const rows=groups.map(g=>`<tr><td><button class="link" data-party="${g.contact}">${esc(names.get(g.contact))}</button>${emailed('statement',g.contact)}${ageBar(g.amounts,Number(g.total)/Number(groups[0].total))}</td>${cells(g.amounts,g.total)}
        <td><div class="actions"><button data-settle="${g.contact}">${invoice?'Receive':'Record payment'}</button>${invoice?`<button data-statement="${g.contact}">↓ Statement</button>${mail?`<button data-email="${g.contact}" data-email-kind="statement">Email</button>`:''}`:''}</div></td></tr>`).join('')
      const total=ageTotals(groups)
      el('docList').innerHTML=rows?`<div class="ages">${table([party,...ages.map(([label])=>label),'Total',''],
        rows+`<tr class="sum"><td>Total</td>${cells(total,sum(open))}<td></td></tr>`,'cards')}</div><p id="listError" role="alert"></p>`:
        `<p class="empty">${invoice?'Nobody owes you anything.':"You don't owe anything."}</p>`
    }
    let only=null // The customer or vendor chosen from the balances. Names can overlap, so the search can't stand in for it.
    function list() {
      el('docFilters').hidden=tab>0
      el('orderFilters').hidden=tab!==3
      el('shipmentFilters').hidden=tab!==4
      el('newDoc').textContent='+ New '+(tab===2?'estimate':kind)
      if (tab===5) return aging()
      if (tab===1) return balances()
      if (tab===3) return fromApp('orders',readOrders,()=>orderList({escapeText:esc,money,table,shared,filter:el('orderFilter').value,query:el('orderSearch').value.toLowerCase().trim(),readOnly}))
      if (tab===4) return fromApp('shipments',()=>read('shipping'),()=>shipmentList({escapeText:esc,table,shared,filter:el('shipmentFilter').value,query:el('shipmentSearch').value.toLowerCase().trim(),readOnly}))
      if (tab===2) return el('docList').innerHTML=estimateList({escapeText:esc,money,table,books,today,readOnly,mail,emailed})
      const q=el('docSearch').value.toLowerCase().trim(), filter=el('docFilter').value
      const visible=docs.filter(d=>(only?d.contact===only:(d.number+' '+d.party+' '+names.get(d.contact)).toLowerCase().includes(q)) &&
        (filter==='All' || (filter==='Unpaid' && d.balance) || (filter==='Partial' && d.paid && d.balance) || (filter==='Awaiting delivery' && held.has(d.id)) || d.status===filter))
        .sort(['Unpaid','Overdue'].includes(filter) ? (a,b)=>a.due<b.due?-1:a.due>b.due?1:a.id-b.id : (a,b)=>a.day<b.day?1:a.day>b.day?-1:b.id-a.id)
      const rows=visible.map(d=>`<tr><td><button class="link" data-detail="${d.id}">${esc(d.number)}</button></td>
        <td class="left">${esc(d.party)}<small>Issued ${dayLabel(d.day)}${filesOf(d.id).length?` · ${filesOf(d.id).length} file${filesOf(d.id).length>1?'s':''}`:''}</small></td><td class="left" data-label="Due">${dayLabel(d.due)}</td>
        <td class="tag"><span class="${d.status}">${d.status}</span>${held.has(d.id)?`<small>${held.get(d.id)?'Awaiting delivery':'Delivery not checked'}</small>`:''}</td><td class="right of${d.balance===BigInt(d.total)?' same':''}">${money(BigInt(d.total))}</td>
        <td class="wide">${money(d.paid)}</td><td class="main${d.balance?'':' zero'}"><b>${money(d.balance)}</b></td>
        <td class="right">${d.balance?`<button data-pay="${d.id}">${invoice?'Receive':'Record payment'}</button>`:`<button data-detail="${d.id}">View</button>`}</td></tr>`).join('')
      el('docList').innerHTML=rows?table([title,party,'Due','Status','Total',invoice?'Received':'Paid','Balance',''],rows,'cards'):
        `<p class="empty">${docs.length?'No matching records.':'No '+kind+'s yet. Create one to start tracking payments.'}</p>`
    }
    async function read(url) {
      const response=await fetch(url)
      if (!response.ok) throw Error(await response.json())
      return response.json()
    }
    function readOrders() {return read('purchasing')} // Hoisted, because a bill's delivery is checked above.
    async function fromApp(what,ask,html) {
      const show=()=>{el('docList').innerHTML=html()}, chosen=tab
      if (shared) return show()
      el('docList').innerHTML=`<p class="empty">Reading ${what}…</p>`
      let found
      try {
        found=await ask()
      } catch(err) {found={error:err instanceof TypeError?'Could not reach Ledger. Reload and try again.':err.message}}
      if (tab!==chosen || !root.isConnected) return
      if (found.error) return el('docList').innerHTML=`<p class="empty" role="alert">${esc(found.error)}</p>`
      shared=found
      show()
    }
    el('orderSearch').oninput=el('orderFilter').onchange=el('shipmentSearch').oninput=el('shipmentFilter').onchange=list
    el('docSearch').oninput=()=>{only=null;list()}
    el('docFilter').onchange=list
    list()
    for (const id of ['repeating','reviewReady']) if (el(id)) el(id).onclick=repeating.list

    function panel(heading,body,submit,send) {
      delete dialog.dataset.draftBill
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

    // An estimate uses the same form. from is the estimate to change, or to make an invoice from.
    // order is the purchasing order a bill is for, or the shipment an invoice is for. Its items keep the line they came from.
    function newDoc(estimating,from,order) {
      const jobs=books.jobs.filter(j=>j.active)
      const past=pastItems(books,kind,new Set(categories.map(a=>a.code)))
      const parties=contacts.filter(c=>c.active).map(c=>c.name)
      const number=order && !invoice?'':from && estimating?from.number:from || estimating?nextNumbers(estimating?books.estimates:docs,1)[0]:''
      panel(estimating?from?'Edit estimate '+from.number:'New estimate':order?(invoice?'Invoice for shipment ':'Bill for order ')+order.id:from?'Invoice from estimate '+from.number:'New '+kind,`<div class="docFields">
        <label>${party}<input name="party" maxlength="100" required list="parties"></label>
        <datalist id="parties">${parties.map(p=>`<option value="${esc(p)}"></option>`).join('')}</datalist>
        <label>${estimating?'Estimate':title} number<input name="number" maxlength="40" required value="${esc(number)}"></label>
        <label>${estimating?'Date':'Issue date'}<input type="date" name="date" value="${estimating && from?from.day:today}" required></label>
        <label>${estimating?'Valid until (optional)':'Due date'}<input type="date" name="due" ${estimating?`value="${from?.expires||''}"`:'required'}></label></div>
        ${invoice?`<label>Sales tax<select name="tax_rate" id="taxRate"><option value="">No sales tax</option>${rates.map(r=>
          option(r.id,r.name+' · '+percent(r.rate))).join('')}</select><small id="taxHint">${rates.length?'':'Add a rate on the Sales tax page to charge tax.'}</small></label>`:''}
        ${jobs.length && !estimating?`<label>Job (optional)<select name="job"><option value="">None</option>${jobs.map(j=>option(j.id,j.name)).join('')}</select></label>`:''}
        <datalist id="pastItems">${[...past.values()].slice(0,300).map(i=>`<option value="${esc(i.description)}">${money(BigInt(i.price))}</option>`).join('')}</datalist>
        <div id="items"></div><button type="button" id="addItem">+ Add item</button>
        <p class="billTotal" id="billTotal" aria-live="polite"></p>
        <small>${estimating?"An estimate doesn't change your books until you make it an invoice.":`Posting updates ${invoice?'receivables and revenue':'payables and the selected accounts'} immediately. Posted items cannot be edited.`}</small>`,
      estimating?'Save estimate':'Post '+kind,fields=>[estimating?'estimates':'documents',{...(estimating?from && {id:from.id}:{kind,...(order?{[invoice?'shipment':'order']:order.id}:from && {estimate:from.id})}),...fields,...(!estimating && {job:fields.job?Number(fields.job):null}),tax_rate:fields.tax_rate?Number(fields.tax_rate):null,items:[...el('items').children].map(row=>({
        description:row.querySelector('input').value,code:row.querySelector('select').value,
        ...(row.dataset.line && {line:Number(row.dataset.line)}),quantity:row.querySelector('.qty').value,price:row.querySelector('.price').value.trim(),
        taxable:!!el('taxRate')?.value && row.querySelector('.taxable').checked
      }))}])
      function update() {
        let total=0n, base=0n
        const rate=rates.find(r=>r.id===Number(el('taxRate')?.value))
        for (const row of el('items').children) row.querySelector('.taxBox').hidden=!rate
        if (order) for (const row of el('items').querySelectorAll('[data-line]')) {
          const line=order.lines.find(l=>l.line===Number(row.dataset.line))
          row.querySelector('.orderNote').innerHTML=esc(invoice?`${shipmentLineSummary(line)} · ${unitsLeft(line)} to invoice`:`${line.limit} ordered · ${line.received} received · ${line.billed} billed`)+
            (invoice?shippedWarnings:lineWarnings)(line,Number(row.querySelector('.qty').value)||0,parseCents(row.querySelector('.price').value),money).map(n=>`<b>${esc(n)}</b>`).join('')
        }
        for (const row of el('items').children) {
          const q=parseQuantity(row.querySelector('.qty').value),price=parseCents(row.querySelector('.price').value)
          if (!q || price===null) {
            el('billTotal').textContent='Enter a quantity and a unit price for each item. Quantities can have two decimal places.'
            return
          }
          const value=itemAmount({...q,price})
          total+=value
          if (row.querySelector('.taxable').checked) base+=value
        }
        const tax=rate?taxAmount(base,rate.rate):0n
        el('billTotal').textContent=rate?`Subtotal ${money(total)} · Tax ${money(tax)} · Total ${money(total+tax)}`:'Total '+money(total)
      }
      function add(item) {
        const row=document.createElement('div')
        row.className='docItem'
        row.innerHTML=`<label>Description<input required maxlength="200" list="pastItems" autocomplete="off"></label>
          <label>Account<select required><option value="">Select account</option>${accountOptions(categories)}</select></label>
          <label>Quantity<input class="qty" required value="1" inputmode="decimal" maxlength="9"></label>
          <label>Unit price<input class="price" required placeholder="0.00" inputmode="decimal" maxlength="13"></label>
          <button type="button" aria-label="Remove item">×</button>
          <label class="taxBox" hidden><input class="taxable" type="checkbox" checked>Taxable</label>`
        // Only fills what is still empty, so nothing a person typed changes.
        row.querySelector('input').onchange=e=>{
          const last=past.get(e.target.value.trim().toLowerCase()), code=row.querySelector('select'), price=row.querySelector('.price')
          if (item?.warning || !last || code.value || price.value) return
          code.value=last.code
          price.value=decimal(BigInt(last.price))
          if (el('taxRate')?.value) row.querySelector('.taxable').checked=last.taxable
          update()
        }
        row.querySelector('button').onclick=()=>{
          if (el('items').childElementCount>1) row.remove()
          globalThis.suiteDrafts?.save()
          update()
        }
        if (item) {
          row.querySelector('input').value=item.description
          row.querySelector('select').value=item.code
          row.querySelector('.qty').value=itemQuantity(item)
          row.querySelector('.price').value=item.price===null?'':decimal(BigInt(item.price))
          row.querySelector('.taxable').checked=!!item.taxable || !from.tax_name
          if (item.line != null) {
            row.dataset.line=item.line
            row.insertAdjacentHTML('beforeend','<small class="orderNote" aria-live="polite"></small>')
          }
        }
        el('items').append(row)
        update()
      }
      el('items').oninput=update
      if (invoice) el('taxRate').onchange=update
      // A saved contact fills in its payment terms and tax status until the person changes them.
      const fields=el('billForm').elements
      let dueSet=!!estimating
      fields.due.oninput=()=>{dueSet=true}
      function applyContact() {
        const c=contacts.find(c=>c.name.toLowerCase()===fields.party.value.trim().toLowerCase())
        const terms=c?.terms??order?.terms??null
        if (terms!==null && !dueSet && fields.date.value) {
          const due=new Date(fields.date.value+'T00:00:00Z')
          due.setUTCDate(due.getUTCDate()+terms)
          fields.due.value=due.toISOString().slice(0,10)
        }
        if (invoice) {
          el('taxRate').disabled=!!c?.exempt
          if (c?.exempt) el('taxRate').value=''
          el('taxHint').textContent=c?.exempt?c.name+' is exempt from sales tax.':rates.length?'':'Add a rate on the Sales tax page to charge tax.'
        }
        update()
      }
      fields.party.onchange=fields.date.onchange=applyContact
      if (!from && !order) dialog.dataset.draftBill=estimating?'estimate':'new'
      dialog.updateDraft=update
      el('addItem').onclick=()=>{add();globalThis.suiteDrafts?.save()}
      if (!from) return add()
      from.items.forEach(add)
      fields.party.value=from.party
      if (rates.some(r=>r.id===from.rate_id)) el('taxRate').value=from.rate_id
      applyContact()
      if (from.tax_name && !el('taxRate').value)
        el('billError').textContent=`This estimate charged ${from.tax_name}, which can't be used now. Check the sales tax before you save.`
    }

    // The account comes from the last bill or invoice for this contact, because orders and shipments don't have one.
    function fromOrderOrShipment(o,lines) {
      const saved=contacts.find(c=>c.id===o.contact), party=saved?.name??(o.party||'').trim().slice(0,100)
      const last=docs.filter(d=>names.get(d.contact).toLowerCase()===party.toLowerCase() && !d.void_entry && !d.opening).sort((a,b)=>b.id-a.id)[0]
      const code=categories.some(a=>a.code===last?.items[0].code)?last.items[0].code:categories.length===1?categories[0].code:''
      newDoc(false,{party,items:lines.map(l=>({...l,code}))},o)
    }

    function details(d) {
      const onJob=books.jobs.find(j=>j.id===books.entry_jobs.find(e=>e.entry===d.id)?.job)
      const lines=new Map([...books.bill_orders.map(o=>({...o,source:'Order '+o.purchase_order})),...books.invoice_shipments.map(o=>({...o,source:'Shipment '+o.shipment}))]
        .filter(o=>o.document===d.id).map(o=>[o.item,o]))
      const rows=d.items.map((i,n)=>`<tr><td>${esc(i.description)}<small>${accountName(i.code)}${i.taxable?' · Taxable':''}${lines.has(n)?` · ${esc(lines.get(n).source)}, line ${lines.get(n).line}`:''}</small></td>
        <td data-label="Qty">${itemQuantity(i)}</td><td data-label="Unit price">${money(BigInt(i.price))}</td><td>${money(itemAmount(i))}</td></tr>`).join('')
      const line=(name,n)=>`<div><dt>${name}</dt><dd>${money(n)}</dd></div>`
      const payments=d.payments.map(p=>`<tr><td>${dayLabel(p.day)}</td><td>${accountName(p.code)}<small>${esc(p.reference||'')}</small>${wholes.get(p.id)>BigInt(p.cents)?`<small>Part of a ${money(wholes.get(p.id))} payment</small>`:''}</td>
        <td>${journal(p.id,'#'+p.id)}</td><td>${money(BigInt(p.cents))}</td>${readOnly?'':`<td><button type="button" data-undo="${p.id}">Undo</button></td>`}</tr>`).join('')
      const undone=books.undone.filter(p=>p.document===d.id).map(p=>`<li>${money(BigInt(p.cents))} on ${dayLabel(p.day)} · ${journal(p.id,'#'+p.id)}, reversed by ${journal(p.reversal,'#'+p.reversal)}</li>`).join('')
      const credits=d.credits.map(c=>`<tr><td>${dayLabel(c.day)}</td><td>${esc(c.reason||'–')}${c.refund_entry?`<small>${money(BigInt(c.refund))} refunded · ${accountName(c.code)} · ${journal(c.refund_entry,'#'+c.refund_entry)}</small>`:''}</td>
        <td>${journal(c.id,'#'+c.id)}</td><td>${money(BigInt(c.cents))}</td></tr>`).join('')
      panel(title+' '+d.number,`<p><b>${esc(d.party)}</b> <span class="${d.status} tag">${d.status}</span></p>
        ${d.void_entry?`<p>Voided ${dayLabel(d.void_day)} · ${journal(d.void_entry,'Journal #'+d.void_entry)}</p>`:''}
        <p>Issued ${dayLabel(d.day)} · Due ${dayLabel(d.due)} · ${journal(d.id,'Journal #'+d.id)}${onJob?' · Job: '+esc(onJob.name):''}</p>
        ${held.has(d.id)?`<p class="warning">${esc(deliveryNote(held.get(d.id)))}</p>`:''}
        ${table(['Description','Qty','Unit price','Amount'],rows,'slim items')}
        <dl class="sums">${d.tax_rate?line('Subtotal',BigInt(d.total)-BigInt(d.tax))+line(`${esc(d.tax_name)} ${percent(d.tax_rate)}`,BigInt(d.tax)):''}${line('Total',BigInt(d.total))}
          ${line('Paid',d.paid)}${d.credited?line('Credited',d.credited):''}${line('Balance',d.balance)}</dl>
        <h3>Payment history</h3>${payments?table(['Date','Account / reference','Journal','Amount',...(readOnly?[]:[''])],payments,'slim buttoned'):'<p>No payments recorded.</p>'}
        ${undone?`<h3>Undone payments</h3><ul>${undone}</ul>`:''}
        ${credits?`<h3>Credits</h3>${table(['Date','Reason','Journal','Amount'],credits,'slim')}`:''}
        ${fileSection(filesOf(d.id),readOnly,esc)}
        ${books.emails.filter(e=>e.kind==='invoice' && e.item===d.id).map(e=>`<p>Emailed to ${esc(e.recipient)} on ${sentOn(e)}</p>`).join('')}
        <div class="actions">${invoice?`<button type="button" data-pdf="${d.id}">↓ PDF</button>`:''}
        ${invoice && !readOnly && !d.void_entry && mail?`<button type="button" data-email="${d.id}" data-email-kind="invoice">Email</button>`:''}
        ${!readOnly && !d.void_entry && !d.opening?`<button type="button" data-repeat="${d.id}">Repeat</button>`:''}
        ${d.balance?`<button class="primary" type="button" data-pay="${d.id}">Record payment</button>`:''}
        ${!readOnly && !d.void_entry && d.credited<BigInt(d.total)?`<button type="button" data-credit="${d.id}">Credit or refund</button>`:''}
        ${!d.void_entry && !d.payments.length && !d.credits.length && !d.opening?`<button type="button" data-void="${d.id}">Void ${kind}</button>`:''}</div>`)
      if (el('attach')) el('attach').onchange=e=>changeFiles(d.id,[...e.target.files].map(file=>()=>attachFile(d.id,file)))
    }

    function letterhead(then) {
      const l=books.letterhead||{name:company}
      const box=(label,name,max,type='text',more='')=>`<label>${label}<input name="${name}" type="${type}" maxlength="${max}" value="${esc(l[name]||'')}" ${more}></label>`
      panel('Business details',`<p>${then?`Add these once, then download the ${then}.`:'These appear on the invoices and statements you download.'} Your customers will see them.</p>
        ${box('Business name','name',100,'text','required')}
        <label>Address<textarea name="address" rows="3" maxlength="300">${esc(l.address||'')}</textarea></label>
        <div class="docFields">${box('Email','email',254,'email')}${box('Phone','phone',40,'tel')}</div>
        <label>How to pay (optional)<textarea name="payment" rows="4" maxlength="600" placeholder="Make checks payable to…">${esc(l.payment||'')}</textarea></label>`,
      'Save',fields=>['letterhead',fields])
    }

    async function download(button,what,url,data,name) {
      const error=el(what==='invoice'?'billError':'listError')
      if (!books.letterhead) {
        if (readOnly) error.textContent='Ask an owner or bookkeeper to add the business details first.'
        else letterhead(what)
        return
      }
      button.disabled=true
      error.textContent=''
      try {
        const response=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
        if (!response.ok) throw Error(await response.json())
        const a=document.createElement('a')
        a.download=`${name}.pdf`.replace(/[\\/:*?"<>|]/g,'-')
        a.href=URL.createObjectURL(await response.blob())
        a.click()
        setTimeout(()=>URL.revokeObjectURL(a.href),30000)
      } catch(err) {
        error.textContent=err instanceof TypeError?'Could not download. Check your connection and try again.':err.message
      } finally {button.disabled=false}
    }

    async function changeFiles(id,steps) {
      let problem=''
      dialog.inert=true
      el('billError').textContent='Saving…'
      try {
        for (const step of steps) await step()
      } catch(err) {problem=err instanceof TypeError?'Save unconfirmed. Refresh before retrying.':err.message}
      try {
        if (dialog.open) reopen=id
        await load()
      } finally {
        reopen=null
        dialog.inert=false
        el('billError').textContent=problem
      }
    }

    // kind is an invoice, estimate or statement. item is its id, or the customer's for a statement.
    function email(kind,item) {
      const from=kind==='estimate'?books.estimates.find(e=>e.id===item):docs.find(d=>d.id===item)
      if (!books.letterhead?.email) {
        el(kind==='invoice'?'billError':'listError').textContent='Add your email under Business details first. Your customers\' replies go there.'
        return
      }
      const contact=contacts.find(c=>c.id===(kind==='statement'?item:from.contact)), more={invoice:'the balance, the due date and how to pay',estimate:'the total',statement:'the balance and how to pay'}
      panel('Email '+kind+' '+(kind==='statement'?'to '+contact.name:from.number),`<p>Sends the PDF to your customer now. Replies go to ${esc(books.letterhead.email)}.</p>
        <label>To<input type="email" name="to" required maxlength="254" value="${esc(contact?.email||'')}"></label>
        <label>Message (optional)<textarea name="message" rows="4" maxlength="1000" placeholder="Thanks for your business."></textarea></label>
        <p><small>The email also gives ${more[kind]}.</small></p>`,
      'Send email',fields=>['email',{kind,item,date:today,...fields}])
    }

    function voidDoc(d) {
      panel('Void '+kind+' '+d.number,`<p>Use this for a mistake or a cancelled ${kind}. Ledger adds an entry that reverses it, and both stay in the journal. The number can't be used again${invoice?'':' for this vendor'}.</p>
        <label>Void date<input type="date" name="date" required min="${d.day}" max="${today}" value="${today}"></label>`,
      'Void '+kind,fields=>['void',{document:d.id,...fields}])
    }

    // Reverses a whole payment, so everything it covered is unpaid again.
    function undoPayment(id) {
      const parts=docs.filter(d=>d.payments.some(p=>p.id===id)), paid=parts[0].payments.find(p=>p.id===id)
      panel('Undo payment',`<p><b>${money(wholes.get(id))}</b> on ${dayLabel(paid.day)} · ${esc(names.get(parts[0].contact))} · ${kind}${parts.length>1?'s':''} ${parts.map(d=>esc(d.number)).join(', ')}</p>
        <p>Use this when the payment was entered by mistake. Ledger adds an entry that reverses it, and ${parts.length>1?`these ${kind}s are`:`this ${kind} is`} unpaid again. Then you can record it correctly. No money moves.${invoice?' To send money back to a customer, use a credit instead.':''}</p>
        <label>Date of the reversal<input type="date" name="date" required min="${paid.day}" max="${today}" value="${paid.day>(books.closed||'')?paid.day:today}"></label>`,
      'Undo payment',fields=>['reverse',{entry:id,...fields}])
    }

    // A return can fit several invoices with different prices or payments.
    function creditReturn(s) {
      const matches=returnInvoices(s,books)
      if (!matches.length) return panel('Check the invoice','<p role="alert">This return has no matching invoice in the loaded books. Reload the page and check the shipment again.</p>')
      const choices=matches.map(returned=>{
        const d=docs.find(d=>d.id===returned.document)
        return {d,returned,left:creditAmounts(d,returned)}
      }).filter(choice=>choice.left.some(amount=>amount>0n))
      if (!choices.length) return panel('Review previous credits',`<p>The returned items on shipment <b>${esc(s.id)}</b> have no value left to credit. Check the credits on the original invoices before closing the shipment.</p>`)
      const open=({d,returned,left})=>credit(d,returned,left)
      if (choices.length===1) return open(choices[0])
      panel('Choose an invoice to credit',`<p>Shipment <b>${esc(s.id)}</b> · ${s.to_credit} ${s.to_credit===1?'unit':'units'} left to credit. Choose one invoice at a time. Item prices exclude tax.</p>
        <div class="returnChoices">${choices.map(({d,returned,left})=>`<button type="button">
          Invoice ${esc(d.number)} · ${dayLabel(d.day)} · ${money(d.balance)} unpaid
          ${returned.items.filter(r=>left[r.item]).map(({item,quantity})=>`<small>${esc(d.items[item].description)} · ${quantity} × ${money(BigInt(d.items[item].price))} · up to ${money(left[item])}</small>`).join('')}
        </button>`).join('')}</div>`)
      dialog.querySelectorAll('.returnChoices button').forEach((button,i)=>{button.onclick=()=>{
        open(choices[i])
        el('creditItems').querySelector('input').focus()
      }})
    }

    // returned is what came back on a shipment: the units of each item, and which returns they were.
    function credit(d,returned,left=creditAmounts(d,returned)) {
      const back=new Map(returned?.items.map(r=>[r.item,r.quantity]))
      const accounts=books.accounts.filter(a=>['Revenue','Expense'].includes(a.kind))
      panel('Credit '+kind+' '+d.number,`<p><b>${esc(d.party)}</b> · ${money(d.balance)} unpaid · ${money(d.paid)} paid</p>
        <fieldset id="creditItems"><legend>What to credit${d.tax_rate?', before sales tax':''}</legend>${d.items.map((i,n)=>left[n]?`<div class="applyRow" data-item="${n}">
          <label class="tick"><input type="checkbox"><span>${esc(i.description)}<small>${back.has(n)?`${back.get(n)} returned · `:''}${money(left[n])} left to credit${i.taxable?' · Taxable':''}</small></span></label>
          <input aria-label="Credit for ${esc(i.description)}" inputmode="decimal" maxlength="13" placeholder="0.00"></div>`:'').join('')}</fieldset>
        ${d.opening?`<label>Account<select name="account" required><option value="">Select account</option>${accountOptions(accounts)}</select><small>This came from before Ledger, so choose what the credit is for.</small></label>`:''}
        <p class="billTotal" id="creditTotal" aria-live="polite"></p>
        <label id="refundFrom" hidden>${invoice?'Refund from':'Refund received in'}<select name="code" required disabled><option value="">Choose cash account</option>${accountOptions(cash)}</select></label>
        <div class="docFields"><label>Date<input type="date" name="date" required min="${d.day}" max="${today}" value="${today}"></label>
        <label>Reason (optional)<input name="reason" maxlength="200" value="${esc(returned?.reason.slice(0,200)||'')}" placeholder="Returned, discount, billing mistake…"></label></div>
        <p>Credits can't be edited. ${invoice?'A refund records money you send back':'A refund records money the vendor sends back'}. No money moves.</p>`,
      'Post credit',fields=>{
        const items=rows.filter(r=>r.tick.checked).map(r=>({item:r.item,amount:r.box.value.trim()}))
        if (!items.length) throw Error('Choose at least one item to credit.')
        const units=returned?.items.filter(r=>items.some(i=>i.item===r.item))
        return ['credits',{document:d.id,...fields,items,...(units?.length && {returned:units})}]
      })
      const rows=[...el('creditItems').querySelectorAll('.applyRow')].map(row=>({item:Number(row.dataset.item),tick:row.querySelector('[type=checkbox]'),box:row.querySelector('[inputmode]')}))
      function update() {
        const chosen=rows.filter(r=>r.tick.checked).map(r=>({taxable:d.items[r.item].taxable,value:parseCents(r.box.value)}))
        const add=list=>list.reduce((n,c)=>n+(c.value||0n),0n)
        const tax=chosen.length?creditTax(d,add(chosen.filter(c=>c.taxable))):0n, total=add(chosen)+tax
        const refund=total>d.balance?total-d.balance:0n
        el('refundFrom').hidden=el('refundFrom').querySelector('select').disabled=!refund
        el('saveBill').textContent=refund?'Post credit and refund':'Post credit'
        el('creditTotal').textContent=chosen.some(c=>c.value===null)?'Enter an amount for each item you chose.':
          `Credit ${money(total)}${tax?` with ${money(tax)} sales tax`:''} · ${refund?`Refund ${money(refund)}`:`New balance ${money(d.balance-total)}`}`
      }
      for (const row of rows) bindCreditRow(row,decimal(left[row.item]),back.has(row.item),update)
      update()
    }

    // Starts from one item, or from everything a customer or vendor has unpaid.
    async function payment(contact,chosen) {
      await checked
      if (!root.isConnected) return
      const unpaid=open.filter(d=>d.contact===contact).sort((a,b)=>(b===chosen)-(a===chosen))
      const first=unpaid.reduce((day,d)=>d.day<day?d.day:day,today), from=chosen?.day||first
      const used=new Set([...books.documents.flatMap(x=>[x.id,...x.payments.map(p=>p.id)]),...books.reversals.flatMap(r=>[r.id,r.entry])])
      const applied=e=>BigInt(e.lines.find(l=>l.code===control).cents)*(invoice?-1n:1n)
      const covered=e=>unpaid.filter(d=>d.day<=e.day)
      const eligible=books.entries.filter(e=>{
        if (used.has(e.id) || e.day<from || e.day>today || e.lines.length!==2) return false
        if (!e.lines.some(l=>l.code===control) || !e.lines.some(l=>cash.some(a=>a.code===l.code))) return false
        return applied(e)>0n && applied(e)<=sum(covered(e))
      })
      panel(invoice?'Record receipt':'Record bill payment',`<p><b>${esc(names.get(contact))}</b> · ${money(sum(unpaid))} unpaid</p>
        <label>Payment source<select name="existing" id="existing">
        <option value="">Post a new payment</option>${eligible.map(e=>option(e.id,
          '#'+e.id+' · '+dayLabel(e.day)+' · '+money(applied(e))+' · '+e.memo)).join('')}</select></label>
        <fieldset id="paymentFields"><div class="docFields"><label>${invoice?'Deposit to':'Paid from'}<select name="code" required><option value="">Choose ${invoice?'cash account':'account'}</option>${accountOptions(cash)}${cards.length?`<optgroup label="Credit cards and loans">${accountOptions(cards)}</optgroup>`:''}</select></label>
        <label>Payment date<input type="date" name="date" min="${from}" max="${today}" required value="${today}"></label></div></fieldset>
        <fieldset id="applies"><legend>${unpaid.length>1?`${title}s this payment covers`:title}</legend>${unpaid.map(d=>`<div class="applyRow">
          <label class="tick"><input type="checkbox" ${d===chosen?'checked':''}><span>${esc(d.number)} · Due ${dayLabel(d.due)}<small>${money(d.balance)} unpaid</small>${held.has(d.id)?`<small class="late">${esc(deliveryNote(held.get(d.id)))}</small>`:''}</span></label>
          <input aria-label="Amount for ${kind} ${esc(d.number)}" inputmode="decimal" maxlength="13" placeholder="0.00" value="${d===chosen?decimal(d.balance):''}"></div>`).join('')}</fieldset>
        <p class="billTotal" id="payTotal" aria-live="polite"></p>
        <label class="tick" id="payEarly" hidden><input type="checkbox" required disabled><span>Pay before delivery<small>The journal will say so.</small></span></label>
        <label>Reference (optional)<input name="reference" maxlength="80" placeholder="Check number"></label>
        <p>${eligible.length?`Already in the journal? Choose it under Payment source. `:''}This records a payment in Ledger only. No money moves.</p>`,
      'Record payment',({existing,...fields})=>{
        const applies=rows.flatMap(({tick,box},i)=>tick.checked?[{document:unpaid[i].id,amount:box.value.trim()}]:[])
        if (!applies.length) throw Error(`Choose at least one ${kind}.`)
        return ['payments',{...fields,applies,...(existing?{existing:Number(existing)}:{}),...(el('payEarly').hidden?{}:{early:true})}]
      })
      const rows=[...el('applies').querySelectorAll('.applyRow')].map(row=>({tick:row.querySelector('[type=checkbox]'),box:row.querySelector('[inputmode]')}))
      const linked=()=>eligible.find(e=>e.id===Number(el('existing').value))
      function update() {
        const amounts=rows.filter(r=>r.tick.checked).map(r=>parseCents(r.box.value))
        const total=amounts.reduce((n,v)=>n+(v||0n),0n), entry=linked()
        el('billError').textContent=''
        // A payment that is already in the journal has been made, so there is nothing to hold.
        el('payEarly').hidden=el('payEarly').querySelector('input').disabled=!!entry || !rows.some((r,i)=>r.tick.checked && held.has(unpaid[i].id))
        el('payTotal').textContent=amounts.includes(null)?`Enter an amount for each ${kind} you chose.`:
          entry?`${money(total)} of the ${money(applied(entry))} payment applied`:`Total ${invoice?'received':'paid'} ${money(total)}`
      }
      rows.forEach(({tick,box},i)=>{
        tick.onchange=()=>{box.value=tick.checked?decimal(unpaid[i].balance):'';update()}
        box.oninput=()=>{tick.checked=!!box.value.trim();update()}
      })
      el('existing').onchange=()=>{
        const entry=linked()
        el('paymentFields').disabled=el('paymentFields').hidden=!!entry
        el('saveBill').textContent=entry?'Link payment':'Record payment'
        if (entry) {
          const parts=spreadPayment(unpaid.map(d=>d.day<=entry.day?d:{balance:0n}),applied(entry))
          rows.forEach(({tick,box},i)=>{tick.checked=!!parts[i];box.value=parts[i]?decimal(parts[i]):''})
        }
        update()
      }
      update()
    }
    dialog.resumeDraft=(estimate,count)=>{
      if (readOnly) throw Error()
      newDoc(estimate)
      for(let i=1;i<count;i++)el('addItem').onclick()
    }
    el('newDoc').onclick=()=>newDoc(tab===2)
    if (el('letterhead')) el('letterhead').onclick=()=>letterhead()
    root.onclick=dialog.onclick=e=>{
      const b=e.target.closest('button')
      if (!b) return
      const {detail,pay,entry,void:cancel,pdf,statement,settle,party:who,view}=b.dataset
      if (view) {
        tab=Number(view)
        for (const button of el('docViews').children) button.setAttribute('aria-pressed',button===b)
        list()
      }
      if (who) {
        el('docViews').firstElementChild.click()
        only=Number(who)
        el('docSearch').value=names.get(only)
        el('docFilter').value='Unpaid'
        list()
      }
      for (const [id,list,lines] of [[b.dataset.order,'orders',linesToBill],[b.dataset.shipment,'shipments',linesToInvoice]]) if (id) {
        const o=shared[list].find(o=>o.id===id)
        fromOrderOrShipment(o,lines(o))
      }
      if (b.dataset.returned) creditReturn(shared.shipments.find(s=>s.id===b.dataset.returned))
      if (b.dataset.closeShipment) {
        const s=shared.shipments.find(s=>s.id===b.dataset.closeShipment)
        panel(closeShipmentLabel(s),`<p>Close shipment <b>${esc(s.id)}</b> with ${shipmentBalances(s)}. It opens again if those numbers change.</p>
          <label>Reason<input name="reason" maxlength="200" required></label>`,'Close shipment',fields=>['shipments/close',{
            shipment:s.id,to_invoice:s.to_invoice,to_credit:s.to_credit,...fields}])
      }
      const {invoice:accepted,revise,decline,reopen,estimatePdf}=b.dataset, estimate=id=>books.estimates.find(e=>e.id===Number(id))
      if (accepted) newDoc(false,estimate(accepted))
      if (revise) newDoc(true,estimate(revise))
      if (decline || reopen) {
        const {id,number,party:customer}=estimate(decline||reopen)
        panel(decline?'Mark estimate declined':'Reopen estimate',`<p>Estimate <b>${esc(number)}</b> for ${esc(customer)}. ${decline?'You can reopen it later.':'It will be open again.'}</p>`,
          decline?'Mark declined':'Reopen',()=>['estimates',{id,declined:!!decline}])
      }
      if (estimatePdf) download(b,'estimate','estimate-pdf',{estimate:Number(estimatePdf)},'Estimate '+estimate(estimatePdf).number)
      if (statement) download(b,'statement','statement-pdf',{contact:Number(statement),date:today},`Statement ${names.get(Number(statement))} ${today}`)
      const {repeat,skip,stop,unfile}=b.dataset
      if (unfile) {
        const file=books.receipts.find(f=>f.id===Number(unfile))
        changeFiles(file.document,[()=>sendFile({remove:file.id})])
      }
      if (b.dataset.email) email(b.dataset.emailKind,Number(b.dataset.email))
      if (repeat) repeating.start(docs.find(d=>d.id===Number(repeat)))
      if (skip) repeating.confirm('skip',Number(skip))
      if (stop) repeating.confirm('stop',Number(stop))
      if (pdf) download(b,'invoice','invoice-pdf',{document:Number(pdf)},'Invoice '+docs.find(d=>d.id===Number(pdf)).number)
      if (entry && dialog.contains(b)) {
        dialog.close()
        showEntry(entry)
      }
      if (detail) details(docs.find(d=>d.id===Number(detail)))
      if (b.dataset.undo) undoPayment(Number(b.dataset.undo))
      if (cancel) voidDoc(docs.find(d=>d.id===Number(cancel)))
      if (pay) {
        const d=docs.find(d=>d.id===Number(pay))
        payment(d.contact,d)
      }
      if (settle) payment(Number(settle))
      if (b.dataset.credit) credit(docs.find(d=>d.id===Number(b.dataset.credit)))
    }
    if (docs.some(d=>d.id===reopen)) details(docs.find(d=>d.id===reopen))
  }
}
