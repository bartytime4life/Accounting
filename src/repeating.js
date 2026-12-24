// Months or days between them. The server has the same list.
const repeatEvery = {week:[0,7],'2 weeks':[0,14],month:[1,0],quarter:[3,0],year:[12,0]}

// The first date after an invoice. Shorter months use their last day.
function firstRepeat(day,every) {
  const [months,days] = repeatEvery[every], [y,m,d] = day.split('-').map(Number)
  const length = new Date(Date.UTC(y,m-1+months+1,0)).getUTCDate()
  return new Date(days ? Date.UTC(y,m-1,d+days) : Date.UTC(y,m-1+months,Math.min(d,length))).toISOString().slice(0,10)
}

// Numbers that follow the newest invoice's, such as INV-0042 after INV-0041. Blank when it doesn't end in digits.
function nextNumbers(invoices,count) {
  const newest = invoices.reduce((a,b) => a && a.id > b.id ? a : b,null)
  const [,start,digits] = /^(.*?)(\d+)$/.exec(newest?.number || '') || []
  if (digits === undefined) return Array(count).fill('')
  const used = new Set(invoices.map(d => d.number.toLowerCase())), result = []
  for (let n = BigInt(digits)+1n; result.length < count; n++) {
    const number = start+String(n).padStart(digits.length,'0')
    if (!used.has(number.toLowerCase())) result.push(number)
  }
  return result
}

const repeatLabel = every => 'Every '+every

// Dialog contents and requests. The billing screen supplies panel(), which shows a form and sends it.
function createRepeating({escapeText:esc,money,table,panel,books,today,kind}) {
  const all = books.repeats.filter(r => r.kind === kind), ready = all.filter(r => r.next <= today)
  const bill = kind === 'bill', title = bill ? 'Bill' : 'Invoice', a = bill ? 'a bill' : 'an invoice'

  function start(d) {
    const terms = Math.min(365,Math.max(0,(Date.parse(d.due)-Date.parse(d.day))/864e5))
    panel('Repeat '+kind+' '+d.number,`<p>Ledger will have a copy of this ${kind} for <b>${esc(d.party)}</b> ready on each date. Nothing posts until you review it.</p>
      <div class="docFields"><label>How often<select name="every">${Object.keys(repeatEvery).map(e =>
        `<option value="${e}" ${e === 'month' ? 'selected' : ''}>${repeatLabel(e)}</option>`).join('')}</select></label>
      <label>Next ${kind} date<input type="date" name="next" required value="${firstRepeat(d.day,'month')}"></label>
      <label>Due after (days)<input type="number" name="terms" required min="0" max="365" value="${terms}"></label>
      <label>Last ${kind} date (optional)<input type="date" name="last"></label></div>`,
    'Repeat '+kind,fields => ['repeats',{action:'start',document:d.id,...fields,terms:Number(fields.terms)}])
    const form = document.getElementById('billForm').elements
    form.every.onchange = () => { form.next.value = firstRepeat(d.day,form.every.value) }
  }

  function list() {
    // A vendor's next number can't be guessed, so a bill gets its date until a person has the real one.
    const numbers = bill ? ready.map(r => r.next) : nextNumbers(books.documents.filter(d => d.kind === 'invoice'),ready.length)
    const rows = all.map(r => `<tr><td>${esc(r.party)}<small>${esc(r.description)}</small></td>
      <td>${repeatLabel(r.every)}${r.last ? `<small>Until ${dayLabel(r.last)}</small>` : ''}</td><td>${dayLabel(r.next)}</td><td>${money(BigInt(r.total))}</td>
      <td><button type="button" data-skip="${r.id}">Skip next</button> <button type="button" data-stop="${r.id}">Stop</button></td></tr>`).join('')
    panel(`Repeating ${kind}s`,`${ready.length ? `<h3>Ready to post</h3><div id="ready">${ready.map((r,i) => `<div class="readyRow">
        <label class="tick"><input type="checkbox" checked><span>${esc(r.party)}<small>${esc(r.description)} · ${money(BigInt(r.total))}</small></span></label>
        <label>Number<input class="number" required maxlength="40" value="${esc(numbers[i])}"></label>
        <label>${title} date<input class="date" type="date" required max="${today}" value="${r.next}"></label></div>`).join('')}</div>` : ''}
      <h3>All repeating ${kind}s</h3>${rows ? `<div class="repeats">${table([bill ? 'Vendor' : 'Customer','How often','Next','Total',''],rows)}</div>`
        : `<p>None yet. Open ${a} and choose <b>Repeat</b>.</p>`}
      ${rows ? `<p>To change one, stop it, post ${a} with the new details and repeat that.</p>` : ''}`,
    ready.length ? `Post ${kind}s` : '',() => {
      const chosen = [...document.getElementById('ready').children].flatMap((row,i) => row.querySelector('[type=checkbox]').checked
        ? [{id:ready[i].id,next:ready[i].next,number:row.querySelector('.number').value,date:row.querySelector('.date').value}] : [])
      if (!chosen.length) throw Error(`Choose at least one ${kind}.`)
      return ['repeats',{action:'post',invoices:chosen}]
    })
    for (const row of document.querySelectorAll('#ready .readyRow')) row.querySelector('[type=checkbox]').onchange = event => {
      for (const box of row.querySelectorAll('.number,.date')) box.disabled = !event.target.checked
    }
  }

  function confirm(action,id) {
    const r = books.repeats.find(r => r.id === id), skip = action === 'skip'
    panel(skip ? 'Skip '+a : 'Stop repeating',`<p><b>${esc(r.party)}</b> · ${esc(r.description)} · ${money(BigInt(r.total))}</p>
      <p>${skip ? `The ${kind} for ${dayLabel(r.next)} won't be made. The schedule continues after it.` : `No more ${kind}s will be made from this one. Those already posted stay as they are.`}</p>`,
    skip ? 'Skip '+dayLabel(r.next) : 'Stop repeating',() => ['repeats',{action,id,next:r.next}])
  }

  return {count:all.length,ready,start,list,confirm}
}
if (typeof module !== 'undefined') module.exports = {firstRepeat,nextNumbers}
