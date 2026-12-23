function agingReport(books,kind,asOf) {
  if (!/^\d{4}-\d\d-\d\d$/.test(asOf) || !Number.isFinite(Date.parse(asOf)) ||
      new Date(asOf).toISOString().slice(0,10)!==asOf) throw RangeError('Choose a valid reporting date.')
  const buckets=['Current','1–30','31–60','61–90','91+']
  const zero=()=>buckets.map(()=>0n)
  const totals=zero()
  const groups=new Map(books.contacts.filter(c=>c.kind===(kind==='invoice'?'customer':'vendor')).map(c=>[c.id,{contact:c,amounts:zero(),items:[],balance:0n}]))
  const sums=typeof module==='undefined'?documentSums:require('./billing.js').documentSums
  const dates=new Map(books.entries.map(e=>[e.id,e.day]))
  const reversed=new Map()
  for (const p of books.undone) {
    if (p.day>asOf || dates.get(p.reversal)<=asOf) continue
    if (!reversed.has(p.document)) reversed.set(p.document,[])
    reversed.get(p.document).push(p)
  }
  let balance=0n, ledger=0n
  for (const doc of books.documents) {
    if (doc.kind!==kind || doc.day>asOf || (doc.void_day && doc.void_day<=asOf)) continue
    const payments=doc.payments.filter(p=>p.day<=asOf).concat(reversed.get(doc.id)||[])
    const credits=doc.credits.filter(c=>c.day<=asOf)
    const {paid,credited,balance:due}=sums({...doc,void_entry:null,payments,credits})
    if (!due) continue
    const days=Math.max(0,(Date.parse(asOf)-Date.parse(doc.due))/86400000)
    const index=days===0?0:Math.min(4,Math.ceil(days/30))
    const group=groups.get(doc.contact)
    group.items.push({...doc,payments,credits,paid,credited,balance:due,days,index})
    group.balance+=due
    group.amounts[index]+=due
    totals[index]+=due
    balance+=due
  }
  const code=kind==='invoice'?'1100':'2000'
  for (const entry of books.entries) {
    if (entry.day>asOf) continue
    for (const line of entry.lines) {
      if (line.code===code) ledger+=BigInt(line.cents)*(kind==='invoice'?1n:-1n)
    }
  }
  return {asOf,buckets,totals,groups:[...groups.values()].filter(g=>g.items.length),balance,ledger,code,difference:ledger-balance}
}

function agingExport(report,format,decimal) {
  const {asOf,buckets,totals,groups,balance,code,difference,ledger}=report
  const invoice=code==='1100'
  const title=invoice?'Receivables aging':'Payables aging'
  const note=`Account ${code} balance ${decimal(ledger)} USD. Difference ${decimal(difference)} USD. Age is measured in days past due.`
  const rows=[]
  if (format==='csv') {
    const headers=[invoice?'Customer':'Vendor',invoice?'Invoice':'Bill','Posted','Due','Days past due','Original','Net paid','Credited',...buckets,'Outstanding']
    for (const g of groups) {
      for (const d of g.items) {
        rows.push({style:'item',values:[g.contact.name,d.number,d.day,d.due,String(d.days),decimal(BigInt(d.total)),decimal(d.paid),decimal(d.credited),
          ...buckets.map((_,i)=>decimal(i===d.index?d.balance:0n)),decimal(d.balance)]})
      }
    }
    rows.push({style:'total',values:['Total','','','','','','','',...totals.map(decimal),decimal(balance)]})
    return {title,note,headers,rows,period:'As of '+asOf}
  }
  const add=(style,text,amount)=>rows.push({style,values:['',text,amount===undefined?'':decimal(amount)]})
  add('group','Days past due')
  buckets.forEach((label,i)=>add('item',label,totals[i]))
  add('total','Total outstanding',balance)
  for (const g of groups) {
    add('group',g.contact.name)
    for (const d of g.items) add('item',`${d.number} · Due ${dayLabel(d.due)} · ${buckets[d.index]}`,d.balance)
    add('subtotal','Subtotal',g.balance)
  }
  return {title,note,headers:['Code','Description','Amount'],rows,period:'As of '+dayLabel(asOf)}
}

if (typeof module !== 'undefined') module.exports={agingReport,agingExport}
