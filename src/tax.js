// Rates are ten-thousandths of one percent. Keep this rounding the same as tax.py.
const taxAmount = (base,rate) => (base*BigInt(rate)+500000n)/1000000n
// A quantity of 1.25 is stored as 125 per 100. Keep this rounding the same as quantities.py.
const itemAmount = ({quantity,price,per=1}) => (2n*BigInt(quantity)*BigInt(price)+BigInt(per))/BigInt(2*per)
const itemQuantity = ({quantity,per=1}) => String(quantity/per)
function parseQuantity(raw) {
  const [,whole,part=''] = /^(\d{1,6})(?:\.(\d{1,2}))?$/.exec(raw.trim()) || []
  return Number(whole+part) ? {quantity:Number(whole+part),per:10**part.length} : null
}
const percent = rate => String(rate/10000)+'%'
const taxNote = 'Based on invoice dates, whether or not paid. Voids and credits are subtracted on their own date. Sales posted without an invoice are not included.'

function taxReport(books,start='',end='') {
  const groups = new Map()
  const inside = day => day >= start && (!end || day <= end)
  for (const d of books.documents) {
    if (d.kind !== 'invoice' || d.opening) continue
    const label = d.tax_rate ? d.tax_name+' · '+percent(d.tax_rate) : 'No sales tax charged'
    for (const [day,sign] of [[d.day,1n],[d.void_day,-1n]]) {
      if (!day || !inside(day)) continue
      if (!groups.has(label)) groups.set(label,{label,taxed:!!d.tax_rate,taxable:0n,other:0n,tax:0n})
      const group = groups.get(label)
      for (const i of d.items) group[i.taxable ? 'taxable' : 'other'] += sign*itemAmount(i)
      group.tax += sign*BigInt(d.tax)
    }
    for (const c of d.credits) {
      if (!inside(c.day)) continue
      if (!groups.has(label)) groups.set(label,{label,taxed:!!d.tax_rate,taxable:0n,other:0n,tax:0n})
      const group = groups.get(label), taxable = BigInt(c.taxable)
      group.taxable -= taxable
      group.other -= BigInt(c.cents)-BigInt(c.tax)-taxable
      group.tax -= BigInt(c.tax)
    }
  }
  return [...groups.values()].sort((a,b) => b.taxed-a.taxed || a.label.localeCompare(b.label))
}

function taxRows(groups) {
  const rows = [], add = (style,label,amount) => rows.push({style,label,amount,code:'',credit:null,entry:null})
  let sales = 0n, tax = 0n
  for (const g of groups) {
    add('group',g.label)
    if (g.taxed) add('item','Taxable sales',g.taxable)
    if (!g.taxed || g.other) add('item','Nontaxable sales',g.other)
    if (g.taxed) add('subtotal','Sales tax',g.tax)
    sales += g.taxable+g.other
    tax += g.tax
  }
  add('group','All invoices')
  add('item','Sales before tax',sales)
  add('total','Sales tax charged',tax)
  return rows
}

function createTaxPanel({escapeText:esc,money,load,pay}) {
  return (view,books,period,report) => {
    const balance = -books.entries.filter(e => !period.end || e.day <= period.end).flatMap(e => e.lines)
      .filter(l => l.code === '2200').reduce((n,l) => n+BigInt(l.cents),0n)
    view.innerHTML = `${report}<p class="flowNote">${taxNote}</p>
      <div class="taxOwed"><p><b>${balance < 0n ? 'Overpaid '+money(-balance) : 'Sales tax owed '+money(balance)}</b><br>
        Balance of account 2200 at the end of this period, after payments.</p>
        ${balance > 0n ? '<button class="primary" id="payTax">Record tax payment</button>' : ''}</div>
      <div class="taxRates"><h2>Tax rates</h2><p>Enter the combined rate you must charge, from your state or local tax agency. Ledger doesn't look up rates or file returns.</p>
        ${books.tax_rates.map(r => `<div class="role"><span>${esc(r.name)} · ${percent(r.rate)}${r.active ? '' : ' · Off'}</span>
          <button data-toggle="${r.id}" data-active="${r.active}">${r.active ? 'Turn off' : 'Turn on'}</button></div>`).join('')}
        <form id="addRate"><label>Name<input name="name" required maxlength="60" placeholder="City and state"></label>
        <label>Rate (%)<input name="percent" required inputmode="decimal" maxlength="8" placeholder="8.25"></label><button>Add rate</button></form>
        <p role="alert" id="taxError"></p></div>`
    const send = async (button,data) => {
      button.disabled = true
      try {
        const response = await fetch('tax-rates',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
        if (!response.ok) throw Error(await response.json())
        await load()
      } catch (error) {
        view.querySelector('#taxError').textContent = error instanceof TypeError ? 'Save unconfirmed. Reload and check before retrying.' : error.message
        button.disabled = false
      }
    }
    view.querySelector('#addRate').onsubmit = event => {
      event.preventDefault()
      send(event.submitter,Object.fromEntries(new FormData(event.target)))
    }
    view.querySelectorAll('[data-toggle]').forEach(b => {
      b.onclick = () => send(b,{id:Number(b.dataset.toggle),active:b.dataset.active !== '1'})
    })
    const button = view.querySelector('#payTax')
    if (button) button.onclick = () => pay(balance)
  }
}

if (typeof module !== 'undefined') module.exports = {taxAmount,itemAmount,itemQuantity,parseQuantity,taxReport,taxRows}
