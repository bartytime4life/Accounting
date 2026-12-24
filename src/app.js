// Journal lines are stored debit-positive. Statements present credit-normal
// accounts with the opposite sign. Keep all arithmetic in integer cents.
function buildReport(books, start='', end='') {
  if (end && start > end) throw new RangeError('Invalid reporting period')
  const entries = books.entries.filter(e => e.day >= start && (!end || e.day <= end))
  const balances = new Map(books.accounts.map(a => [a.code, 0n]))
  for (const entry of entries) {
    for (const {code,cents} of entry.lines) balances.set(code, balances.get(code) + BigInt(cents))
  }
  const totals = {Asset:0n, Liability:0n, Equity:0n, Revenue:0n, Expense:0n}
  const accounts = books.accounts.map(a => {
    const balance = balances.get(a.code)
    const amount = ['Asset','Expense'].includes(a.kind) ? balance : -balance
    totals[a.kind] += amount
    return {...a, balance, amount}
  })
  const income = totals.Revenue - totals.Expense
  totals.Equity += income
  const difference = totals.Asset - totals.Liability - totals.Equity
  return {entries, accounts, totals, income, difference}
}

function presetDates(preset, now=new Date()) {
  const year = now.getFullYear(), month = now.getMonth()
  const iso = (y,m,d) => new Date(Date.UTC(y,m,d)).toISOString().slice(0,10)
  let start = '', end = iso(year,month,now.getDate())
  switch (preset) {
    case 'All dates': end = ''; break
    case 'Year to date': start = iso(year,0,1); break
    case 'Month to date': start = iso(year,month,1); break
    case 'Last month': start = iso(year,month-1,1); end = iso(year,month,0); break
    case 'Last year': start = iso(year-1,0,1); end = iso(year,0,0); break
    case 'Last month end': end = iso(year,month,0); break
    case 'Last year end': end = iso(year,0,0); break
  }
  return {preset, start, end}
}

function cashFlow(books, start='', end='') {
  const roles = new Map(books.accounts.map(a => [a.code,a.role]))
  const groups = new Map(['Operating','Investing','Financing','Review'].map(k => [k,[]]))
  let opening = 0n, closing = 0n
  const cash = books.accounts.filter(a => a.role === 'Cash')
  for (const e of books.entries) {
    if (end && e.day > end) continue
    let net = 0n
    const other = []
    for (const l of e.lines) {
      if (roles.get(l.code) === 'Cash') net += BigInt(l.cents)
      else other.push(l)
    }
    closing += net
    // Balances brought from another system are where cash began, not money received.
    if (e.day < start || e.opening) { opening += net; continue }
    if (!net) continue
    // Opposing noncash legs can include gains, trade-ins or unrelated offsets.
    // Do not manufacture gross receipts and payments from those legs.
    if (!other.length || other.some(l => (BigInt(l.cents)>0n) === (net>0n))) {
      groups.get('Review').push({entry:e, amount:net})
    } else {
      for (const l of other) {
        const group = groups.get(roles.get(l.code)) || groups.get('Review')
        group.push({entry:e, code:l.code, amount:-BigInt(l.cents)})
      }
    }
  }
  return {groups, opening, closing, cash}
}

function decimal(n) {
  const a = n < 0n ? -n : n
  return (n < 0n ? '-' : '') + a/100n + '.' + String(a%100n).padStart(2,'0')
}

// Everything about an entry that the Journal search looks at.
function entryText(entry, names) {
  return ['#'+entry.id,entry.day,dayLabel(entry.day),entry.memo,...entry.lines.flatMap(l => {
    const cents = BigInt(l.cents)
    return [l.code,names.get(l.code),decimal(cents < 0n ? -cents : cents)]
  })].join(' ').toLowerCase()
}

// Search words, with amounts written the way entryText has them.
function searchWords(raw) {
  return raw.toLowerCase().replace(/\$(?=\d)/g,'').replace(/(\d),(?=\d{3})/g,'$1').split(/\s+/).filter(Boolean)
}

// Render, download and print from the same signed, integer-cent rows.
function financialRows(page, report, flow) {
  const rows = []
  const add = (style,label,amount,code='',credit=null,entry=null) =>
    rows.push({style,label,amount,code,credit,entry})
  const {accounts,totals,income} = report
  function section(kind,label) {
    add('group',label)
    for (const a of accounts.filter(a => a.kind === kind)) add('item',a.name,a.amount,a.code)
    if (kind === 'Equity') add('earnings','Cumulative earnings',income)
    add('subtotal','Total '+label.toLowerCase(),totals[kind])
  }
  if (page === 2) {
    let d = 0n, c = 0n
    for (const a of accounts) {
      const debit = a.balance > 0n ? a.balance : 0n
      const credit = debit - a.balance
      d += debit
      c += credit
      add('item',a.name,debit,a.code,credit)
    }
    add('total','Total',d,'',c)
  } else if (page === 3) {
    section('Asset','Assets')
    section('Liability','Liabilities')
    section('Equity','Equity')
    add('total','Total liabilities and equity',totals.Liability+totals.Equity)
    if (report.difference) add('warning','Out of balance',report.difference)
  } else if (page === 4) {
    section('Revenue','Revenue')
    section('Expense','Expenses')
    add('total',income < 0n ? 'Net loss' : 'Net income',income)
  } else if (page === 5) {
    const names = new Map(accounts.map(a => [a.code,a.name]))
    let change = 0n
    for (const [group,items] of flow.groups) {
      const review = group === 'Review'
      if (review && !items.length) continue
      add('group',review ? 'Needs review — provisional' : group+' activities')
      let sum = 0n
      for (const {entry,code,amount} of items) {
        const label = dayLabel(entry.day)+' · #'+entry.id+' · '+(code ? names.get(code) : 'Mixed entry')+' · '+entry.memo
        add('item',label,amount,code,null,entry.id)
        sum += amount
      }
      add('subtotal',review ? 'Unclassified cash flow' : 'Net cash from '+group.toLowerCase()+' activities',sum)
      change += sum
    }
    add('group','Cash reconciliation')
    add('item','Beginning cash',flow.opening)
    add('subtotal','Net change in cash',change)
    add('total','Ending cash',flow.closing)
    if (flow.closing !== flow.opening+change) add('warning','Reconciliation difference',flow.closing-flow.opening-change)
  }
  return rows
}

// The income statement with a column for each month, then the total. A first or last month may be part of one.
function monthlyIncome(books, start='', end='') {
  const {entries,accounts} = buildReport(books,start,end), months = []
  if (entries.length) {
    const days = entries.map(e => e.day).sort(), last = (end || days.at(-1)).slice(0,7)
    let [y,m] = (start || days[0]).slice(0,7).split('-').map(Number)
    // Stop at 60 so a mistyped year can't draw thousands of columns.
    for (let month; months.length <= 60 && (month = String(y).padStart(4,'0')+'-'+String(m).padStart(2,'0')) <= last; m === 12 ? (y++, m = 1) : m++) months.push(month)
  }
  if (months.length > 60) return {months,rows:null}
  const at = new Map(months.map((month,i) => [month,i]))
  return {months,rows:incomeColumns(entries,accounts,months.length,e => at.get(e.day.slice(0,7)))}
}

// The income statement with a column for each job that has something in the period, then anything on no job.
function jobIncome(books, start, end, on) {
  const {entries,accounts} = buildReport(books,start,end), kinds = new Map(accounts.map(a => [a.code,a.kind]))
  const counts = entries.filter(e => e.lines.some(l => ['Revenue','Expense'].includes(kinds.get(l.code))))
  const used = new Set(counts.map(e => on.get(e.id))), jobs = books.jobs.filter(j => used.has(j.id))
  const at = new Map(jobs.map((j,i) => [j.id,i]))
  return {jobs:jobs.map(j => j.name),rows:incomeColumns(counts,accounts,jobs.length+1,e => at.get(on.get(e.id)) ?? jobs.length)}
}

// Income statement rows with an amount for each column and the total. column says where an entry goes.
function incomeColumns(entries, accounts, count, column) {
  const blank = () => Array(count+1).fill(0n)
  const sums = new Map(accounts.filter(a => a.kind === 'Revenue' || a.kind === 'Expense').map(a => [a.code,blank()]))
  for (const e of entries) for (const l of e.lines) {
    const sum = sums.get(l.code)
    if (!sum) continue
    sum[column(e)] += BigInt(l.cents)
    sum[count] += BigInt(l.cents)
  }
  const rows = [], net = blank()
  for (const [kind,label] of [['Revenue','Revenue'],['Expense','Expenses']]) {
    const total = blank()
    rows.push({style:'group',label,code:'',amounts:null})
    for (const a of accounts) {
      if (a.kind !== kind || !sums.get(a.code).some(Boolean)) continue
      const amounts = sums.get(a.code).map(n => kind === 'Revenue' ? -n : n)
      amounts.forEach((n,i) => { total[i] += n; net[i] += kind === 'Revenue' ? n : -n })
      rows.push({style:'item',label:a.name,code:a.code,amounts})
    }
    rows.push({style:'subtotal',label:'Total '+label.toLowerCase(),code:'',amounts:total})
  }
  rows.push({style:'total',label:'Net income',code:'',amounts:net})
  return rows
}

function exportData(title,period,rows,note='') {
  const trial = title === 'Trial balance'
  const headers = ['Code','Description',...(trial ? ['Debit','Credit'] : ['Amount'])]
  return {title,period,note,headers,rows:rows.map(r => {
    const values = [r.code,r.label,r.amount == null ? '' : decimal(r.amount)]
    if (trial) values.push(decimal(r.credit))
    return {style:r.style,values}
  })}
}

function csvText(data) {
  function quote(value,numeric=false) {
    if (!numeric && /^\s*[=+@-]/.test(value)) value = "'"+value
    return '"'+value.replaceAll('"','""')+'"'
  }
  const header = ['Report','Period','Currency','Notes','Section','Row type',...data.headers]
  let group = ''
  const body = data.rows.map(({style,values}) => {
    if (style === 'group') group = values[1]
    if (style === 'total' || style === 'warning') group = ''
    return [data.title,data.period,'USD',data.note,group,style,...values]
      .map((v,i) => quote(v,i>=8)).join(',')
  })
  return [header.join(','),...body].join('\r\n')+'\r\n'
}

if (typeof module !== 'undefined') module.exports = {buildReport, presetDates, cashFlow, financialRows, monthlyIncome, jobIncome, exportData, csvText, entryText, searchWords}
else startLedger()

function startLedger() {
  const ranges = ['Year to date','Month to date','Last month','Last year','All dates','Custom']
  const cutoffs = ['Today','Last month end','Last year end','All dates','Custom']
  const periods = [null, presetDates('All dates'), presetDates('Today'), presetDates('Today'), presetDates('Year to date'), presetDates('Year to date')]
  periods[10] = presetDates('Year to date')

  function describe(period) {
    if (!period || (!period.start && !period.end)) return 'All dates'
    const format = day => new Date(day+'T00:00:00Z').toLocaleDateString('en-US',
      {year:'numeric', month:'short', day:'numeric', timeZone:'UTC'})
    if (!period.start) return 'Through '+format(period.end)
    return 'From '+format(period.start)+(period.end ? ' through '+format(period.end) : ' onward')
  }

  // whole adds a column with each amount as a share of it.
  function statement(rows,trial=false,whole=0n) {
    const signed = n => n < 0n ? '('+money(-n)+')' : money(n)
    // Room for a closing parenthesis keeps the digits lined up.
    const cell = n => (n < 0n ? '<td>' : '<td class="plus'+(n ? '' : ' zero')+'">')+signed(n)+'</td>'
    let color = 'net'
    const share = (n,style) => '<td class="share">'+(style === 'item' && n > 0n ? '<svg aria-hidden="true"><rect class="'+color+'" width="'+Math.min(100,Number(n)/Number(whole)*100)+'%" height="100%" rx="3"/></svg>' : '')+(n ? percentOf(n,whole) : '')+'</td>'
    const body = rows.map(({style,label,code,amount,credit,entry}) => {
      if (style === 'group') {
        color = label === 'Expenses' ? 'expense' : 'income'
        return '<tr class="group"><th colspan="'+(whole ? 3 : 2)+'">'+escapeText(label)+'</th></tr>'
      }
      let text = escapeText(label)
      if (code && !trial) text = '<small>'+code+'</small>'+text
      const attr = entry ? 'data-entry="'+entry+'"' : code ? 'data-code="'+code+'"' : style === 'earnings' ? 'id="earnings"' : ''
      if (attr) text = '<button type="button" class="link" '+attr+'>'+text+'</button>'
      if (trial) return '<tr class="'+style+'"><td>'+code+'</td><td>'+text+'</td>'+cell(amount)+cell(credit)+'</tr>'
      return '<tr class="'+style+'"><th scope="row">'+text+'</th>'+(whole ? share(amount,style) : '')+cell(amount)+'</tr>'
    }).join('')
    return trial ? table(['Code','Account','Debit','Credit'],body)
      : '<table class="statement">'+(whole ? '<thead><tr><th scope="col">Account</th><th scope="col">Share of revenue</th><th scope="col">Amount</th></tr></thead>' : '')+'<tbody>'+body+'</tbody></table>'
  }

  function columnTable(heads,rows,by) {
    const signed = n => n < 0n ? '('+money(-n)+')' : n ? money(n) : '—'
    // Work on no job is often most of the total, so it and the total stay out of the columns or the rest would hardly show.
    const drawn = heads.length-(by === 'job' ? 1 : 0), [revenue,expenses] = rows.filter(r => r.style === 'subtotal').map(r => r.amounts.slice(0,drawn))
    const most = [...revenue,...expenses].reduce((a,b) => a > b ? a : b,1n)
    const bars = '<tr class="bars" aria-hidden="true"><th></th>'+revenue.map((n,i) => '<td>'+twinColumns([{value:n,color:'income'},{value:expenses[i],color:'expense'}],most)+'</td>').join('')+'<td></td>'.repeat(heads.length+1-drawn)+'</tr>'
    const body = rows.map(({style,label,code,amounts}) => style === 'group'
      ? '<tr class="group"><th scope="rowgroup">'+label+'</th><td colspan="'+(heads.length+1)+'"></td></tr>'
      : '<tr class="'+style+'"><th scope="row">'+(code ? '<button type="button" class="link" data-code="'+code+'">'+escapeText(label)+'</button>' : label)+'</th>'
        + amounts.map(n => '<td>'+signed(n)+'</td>').join('')+'</tr>').join('')
    return '<div class="scroll" tabindex="0" role="region" aria-label="Income statement by '+by+'"><table class="statement months"><thead><tr><th scope="col">Account</th>'
      + [...heads,'Total'].map(h => '<th scope="col">'+escapeText(h)+'</th>').join('')+'</tr></thead><tbody>'+bars+body+'</tbody></table></div>'
  }

  let download
  async function exportReport(format,data=download,period=periods[page]) {
    if (!data) return
    const filename = [data.title.toLowerCase().replaceAll(' ','-'),period.start,period.end].filter(Boolean).join('_')
    $('#status').textContent = ''
    try {
      let blob
      if (format === 'pdf') {
        const response = await fetch('pdf',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...data,business:books.letterhead?.name || document.documentElement.dataset.company || ''})})
        if (!response.ok) throw Error(await response.json())
        blob = await response.blob()
      } else blob = new Blob(['\uFEFF',csvText(data)],{type:'text/csv;charset=utf-8'})
      const a = document.createElement('a')
      a.download = filename+'.'+format
      a.href = URL.createObjectURL(blob)
      a.click()
      setTimeout(() => URL.revokeObjectURL(a.href),30000)
    } catch (error) {
      $('#status').textContent = 'Could not export report. '+error.message
    }
  }

  const $ = selector => document.querySelector(selector)
  const form = $('#editor'), modal = $('#modal')
  let books, names, plainNames, texts, report, page = 11
  const escapeText = text => String(text).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
  const money = n => '$' + (n / 100n).toLocaleString('en-US') + '.' + String(n % 100n).padStart(2,'0')
  const sides = n => '<td>' + (n > 0n ? money(n) : '—') + '</td><td>' + (n < 0n ? money(-n) : '—') + '</td>'
  const options = list => list.map(x => '<option>' + escapeText(x) + '</option>').join('')
  // looks says how the rows sit on a small screen: as cards or slim.
  const table = (heads, rows, looks=heads[2] === 'Debit' ? 'slim amounts' : '') => '<div class="scroll"><table class="' + looks + '"><thead><tr>' + heads.map(h => '<th>'+h+'</th>').join('') + '</tr></thead><tbody>' + rows + '</tbody></table></div>'
  function startDrafts() {
    const {owner, role} = document.documentElement.dataset
    if (role && !owner) return
    const root = () => document.querySelector('dialog[open]')
    globalThis.suiteDrafts?.start(['Ledger', location.pathname, owner, role], {
      active: () => !!books,
      root,
      context() {
        const box = root()
        return {page, title:box.querySelector('h2')?.textContent, billing:box.dataset.draftBill,
          count:box.querySelectorAll('#lines .line,.docItem').length, request:box === modal ? form.dataset.token : null}
      },
      open(d) {
        if (root() || !Number.isInteger(d.count) || d.count > 1000) return false
        if (d.billing && [7,8].includes(d.page)) {
          page = d.page
          render()
          const bill = $('#billingDialog')
          bill.resumeDraft(d.billing === 'estimate', d.count)
        } else if (d.title === 'New journal entry') {
          $('#post').onclick()
          for (let n=2; n<d.count; n++) addLine()
          if (d.request) form.dataset.token = d.request
        } else if (d.title === 'Add account') $('#create').onclick()
        else if (d.title === 'Cash flow classifications') $('#roles').onclick()
        else if (d.title === 'Close books' && (!role || role === 'owner')) $('#closeBooks').onclick()
        else return false
        return true
      },
      after() {
        if ($('#lines')) update()
        if ($('#billingDialog')?.open) $('#billingDialog').updateDraft?.()
      }
    })
  }
  if (globalThis.suiteDrafts) {
    const closed = new MutationObserver(changes => {
      if (changes.some(change => !change.target.open) && !document.querySelector('dialog[open][id]'))
        globalThis.suiteDrafts.discard()
    })
    for (const box of document.querySelectorAll('dialog[id]'))
      closed.observe(box, {attributes:true,attributeFilter:['open']})
  }
  async function load() {
    try {
      const response = await fetch('books')
      if (!response.ok) throw Error()
      books = await response.json()
      plainNames = new Map(books.accounts.map(a => [a.code, a.name]))
      texts = new WeakMap()
      names = new Map(books.accounts.map(a => [a.code, escapeText(a.name)]))
      $('#kind').innerHTML = '<option value="">All types</option>' + options(books.types)
      $('#status').textContent = ''
      render()
      document.dispatchEvent(new Event('booksready'))
      startDrafts()
    } catch {
      $('#status').textContent = 'Unable to refresh books. Check the server and reload before posting.'
    }
  }

  const accountEntries = code => report.entries.filter(e => e.lines.some(l => l.code === code))

  // Drawing years of entries at once takes seconds, so show the newest and add more on request.
  function journalEntries() {
    const words = searchWords($('#find').value)
    if (!words.length) return report.entries
    return report.entries.filter(e => {
      if (!texts.has(e)) texts.set(e,entryText(e,plainNames))
      return words.every(word => texts.get(e).includes(word))
    })
  }

  function batch(code,from=0,size=100) {
    const entries = code ? accountEntries(code) : journalEntries(), left = entries.length-from-size
    return articles(entries.slice(from,from+size)) + (left > 0 ? '<button type="button" class="more" data-more="'+(from+size)+'" data-of="'+code+'">Show '
      + Math.min(left,size)+' more · '+left.toLocaleString('en-US')+' left</button>' : '')
  }

  function showMore(button,size) {
    const {more,of} = button.dataset
    button.insertAdjacentHTML('afterend',batch(of,Number(more),size))
    const next = button.nextElementSibling
    button.remove()
    return next
  }

  // Entries that belong to something else are corrected there. Bank matches are checked by the server.
  function corrections() {
    const back = new Map(), locked = new Set(books.documents.flatMap(d => [d.id,d.void_entry,...d.payments.map(p => p.id),...d.credits.flatMap(c => [c.id,c.refund_entry])]))
    for (const {id,entry} of books.reversals) {
      back.set(entry,'Reversed by #'+id)
      back.set(id,'Reverses #'+entry)
    }
    return e => back.has(e.id) ? ' <small class="reversed">'+back.get(e.id)+'</small>'
      : e.opening || locked.has(e.id) || document.documentElement.dataset.role === 'accountant' ? '' : ' <button type="button" class="link" data-reverse="'+e.id+'">Reverse</button>'
  }

  function articles(entries) {
    const correct = corrections()
    return entries.map(e => {
      const rows = e.lines.map(l => '<tr><td>'+l.code+'</td><td>'+names.get(l.code)+'</td>'+sides(BigInt(l.cents))+'</tr>').join('')
      return '<article><b>#'+e.id+' · '+dayLabel(e.day)+'</b> '+escapeText(e.memo)+correct(e)+table(['Code','Account','Debit','Credit'],rows)+'</article>'
    }).join('') || '<p class="empty">No matching entries.</p>'
  }

  const bankPanel = createBankPanel({escapeText,money,table,load,record(code,row) {
    $('#post').click()
    form.elements.date.value=row.day
    form.elements.description.value=row.memo.slice(0,200)
    const [bankLine,otherLine]=$('#lines').children
    const n=BigInt(row.cents)
    const value=decimal(n<0n?-n:n)
    bankLine.children[0].value=code
    bankLine.children[n>0n?1:2].value=value
    otherLine.children[n>0n?2:1].value=value
    otherLine.children[0].focus()
    update()
  }})
  const showEntry = id => openPanel('Journal entry #'+id,articles(report.entries.filter(e => e.id === Number(id))))
  const billingPanel = createBillingPanel({exportReport,escapeText,money,decimal,table,load,
    showEntry})
  const contactsPanel = createContactsPanel({escapeText,money,table,load,jobs:createJobsPanel({escapeText,money,table,load})})
  const budgetsPanel = createBudgetsPanel({escapeText,money,decimal,table,load})
  const taxPanel = createTaxPanel({escapeText,money,load,pay(amount) {
    $('#post').click()
    form.elements.description.value = 'Sales tax payment'
    const [owed,cash] = $('#lines').children
    owed.children[0].value = '2200'
    owed.children[1].value = cash.children[2].value = decimal(amount)
    cash.children[0].focus()
    update()
  }})
  const openOpening = createOpeningPanel({escapeText,money,decimal,load,getBooks:()=>books})
  $('#opening').onclick = () => openOpening()
  const openImport = createImportPanel({escapeText,money,decimal,load,getBooks:()=>books,openOpening})
  $('#import').onclick = () => openImport()
  const pictures = createPictures({money,open(period) {
    periods[4] = period
    render()
  }})
  // period is a named one or its dates. view, filter and detail say what to show on the Invoices and Bills pages.
  const homePanel = createHomePanel({escapeText,money,go(to,{period,columns,view,filter,detail}={}) {
    if (to === 'import' || to === 'opening') return $('#'+to).click()
    if (period) periods[to] = typeof period === 'string' ? presetDates(period) : {preset:'Custom',...period}
    if (columns !== undefined) $('#columns').value = columns
    document.querySelector('nav [data-page="'+to+'"]').click()
    if (view !== undefined) $('#docViews [data-view="'+view+'"]').click()
    if (filter) {
      $('#docFilter').value = filter
      $('#docFilter').onchange()
    }
    if (detail) $('#docList [data-detail="'+detail+'"]').click()
  }})
  function render() {
    $('#exports').hidden = true
    download = null
    $('#roles').hidden = page !== 5
    $('#closeBooks').hidden = page !== 1 || !['owner',undefined].includes(document.documentElement.dataset.role)
    $('#view').parentElement.classList.toggle('bare', page === 11)
    document.querySelectorAll('nav button').forEach(button => {
      const current = Number(button.dataset.page) === page
      button.classList.toggle('active', current)
      button.setAttribute('aria-current', current ? 'page' : 'false')
      if (current) {
        $('h1').textContent = button.textContent
        $('#help').hash = button.textContent.toLowerCase().replaceAll(' ','-') // Help opens at the topic for this page.
      }
    })
    $('#filters').hidden = page !== 0
    $('#exportBooks').hidden = $('#create').hidden = $('#opening').hidden = $('#import').hidden = page !== 0
    const period = periods[page]
    $('#dates').hidden = !period
    $('#findLabel').hidden = page !== 1
    $('#columnsLabel').hidden = page !== 4
    $('#pdf').hidden = false
    $('#post').hidden = page >= 7
    if (page === 11) {
      report = buildReport(books)
      homePanel($('#view'), books)
      return
    }
    if (page === 9) {
      contactsPanel($('#view'), books)
      return
    }
    if (page === 12) {
      budgetsPanel($('#view'), books)
      return
    }
    if (page === 7 || page === 8) {
      report = buildReport(books)
      billingPanel($('#view'), books, page === 7 ? 'invoice' : 'bill')
      return
    }
    if (page === 6) {
      report = buildReport(books)
      bankPanel.show($('#view'), books.accounts)
      return
    }
    if (period) {
      const range = page === 1 || page >= 4
      $('#startLabel').hidden = !range
      $('#endLabel').textContent = range ? 'Through' : 'As of'
      $('#preset').innerHTML = options(range ? ranges : cutoffs)
      $('#preset').value = period.preset
      $('#start').value = period.start
      $('#end').value = period.end
      $('#scope').textContent = ''
      if (period.start > period.end && period.end) {
        $('#view').innerHTML = '<p class="empty" role="alert">Choose a start date on or before the end date.</p>'
        return
      }
    }
    report = buildReport(books, period?.start, period?.end)
    if (period) {
      $('#scope').textContent = describe(period) + ' · ' + report.entries.length + (report.entries.length === 1 ? ' entry' : ' entries')
    }
    if (page === 10) {
      const rows = taxRows(taxReport(books,period.start,period.end))
      download = exportData('Sales tax report',describe(period),rows,taxNote)
      $('#exports').hidden = false
      taxPanel($('#view'), books, period, statement(rows))
      return
    }
    if (page === 4 && $('#columns').value) {
      const by = $('#columns').value === 'jobs' ? 'job' : 'month'
      const {months,jobs,rows} = by === 'job' ? jobIncome(books,period.start,period.end,entryJobs(books)) : monthlyIncome(books,period.start,period.end)
      if (!rows || months && !months.length || jobs && !jobs.length) {
        $('#view').innerHTML = '<p class="empty">'+(!rows ? 'Choose a period of five years or less to see it by month.' : jobs ? 'Nothing in this period is on a job. Add jobs under Contacts.' : 'No entries in this period.')+'</p>'
        return
      }
      const heads = jobs ? [...jobs,'No job'] : months.map(m => new Date(m+'-01T00:00:00Z').toLocaleDateString('en-US',{year:'numeric',month:'short',timeZone:'UTC'}))
      const safe = text => /^\s*[=+@-]/.test(text) ? "'"+text : text
      download = {title:'Income statement by '+by,period:describe(period),note:'',headers:['Code','Description',...(jobs ? heads.map(h => '"'+safe(h).replaceAll('"','""')+'"') : months),'Total'],
        rows:rows.map(r => ({style:r.style,values:[r.code,r.label,...(r.amounts?.map(decimal) ?? Array(heads.length+1).fill(''))]}))}
      $('#exports').hidden = false
      $('#pdf').hidden = true // Too many columns for the page.
      $('#view').innerHTML = '<div class="summary"></div>'+columnTable(heads,rows,by)
      pictures.income($('.summary'),books,period,report,false)
      return
    }
    if (page >= 2) {
      const flow = page === 5 ? cashFlow(books,period.start,period.end) : null
      if (flow && !flow.cash.length) {
        $('#view').innerHTML = '<p class="empty">Use Classify accounts to designate at least one cash account.</p>'
        return
      }
      const rows = financialRows(page,report,flow)
      let note = ''
      if (flow) {
        note = 'Cash accounts: '+flow.cash.map(a => a.code+' '+a.name).join(', ')+'.'
        if (flow.groups.get('Review').length) note += ' Provisional totals include unclassified activity. Review the flagged entries.'
      }
      if (page === 3 && !report.difference) note = 'Assets equal liabilities plus equity.'
      download = exportData(page === 5 ? 'Cash flow statement' : $('h1').textContent,describe(period),rows,note)
      $('#exports').hidden = false
      const draw = page > 2 && report.entries.length > 0
      $('#view').innerHTML = (draw ? '<div class="summary"></div>' : '') + (flow ? '<p class="flowNote">'+escapeText(note)+'</p>' : '') +
        statement(rows,page === 2,page === 4 && report.totals.Revenue > 0n ? report.totals.Revenue : 0n) + (page === 3 ? '<p class="check">'+note+'</p>' : '')
      if (draw) {
        const box = $('.summary')
        if (page === 3) pictures.balance(box,report)
        else if (page === 4) pictures.income(box,books,period,report)
        else pictures.cash(box,flow)
      }
      return
    }
    if (page === 1) {
      $('#view').innerHTML = (books.closed ? '<p class="check">Books closed through '+dayLabel(books.closed)+'. Nothing on or before that date can be added or changed.</p>' : '')+batch('')
      const shown = journalEntries().length
      if (shown !== report.entries.length) $('#scope').textContent = describe(period) + ' · ' + shown + ' of ' + report.entries.length + ' entries'
      return
    }
    const query = $('#query').value.trim().toLowerCase()
    const accounts = report.accounts.filter(a => ((!$('#kind').value || a.kind === $('#kind').value)
      && (a.code+' '+a.name).toLowerCase().includes(query)))
    $('#count').textContent = accounts.length + ' accounts'
    let rows = accounts.map(a => {
      const n = BigInt(a.balance)
      const balance = n === 0n ? '$0.00' : n > 0n ? money(n)+' Dr' : money(-n)+' Cr'
      return '<tr><td>'+a.code+'</td><td><button class="link" data-code="'+a.code+'">'+names.get(a.code)+'</button></td>'
        + '<td><span class="'+a.kind+'">'+a.kind+'</span></td><td>'+balance+'</td></tr>'
    }).join('')
    $('#view').innerHTML = rows ? table(['Code','Account','Type','Balance'],rows,'slim typed')
      : '<p class="empty">No accounts match your search.</p>'
  }

  function openPanel(title, body, action) {
    $('h2').textContent = title
    $('#error').textContent = ''
    form.innerHTML = body + (action ? '<footer><button class="primary">'+action+'</button></footer>' : '')
    if (!modal.open) modal.showModal()
  }

  function addLine() {
    const row = document.createElement('div')
    row.className = 'line'
    row.innerHTML = '<select required aria-label="Account"><option value="">Select account</option>'
      + books.accounts.map(a => '<option value="'+a.code+'">'+a.code+' · '+names.get(a.code)+'</option>').join('')
      + '</select>' + ['Debit','Credit'].map(side => '<input aria-label="'+side+'" inputmode="decimal" maxlength="13" placeholder="0.00">').join('')
      + '<button type="button" aria-label="Remove line">×</button>'
    row.lastElementChild.onclick = () => {
      if ($('#lines').childElementCount > 2) row.remove()
      globalThis.suiteDrafts?.save()
      update()
    }
    $('#lines').append(row)
    update()
  }

  function lines() {
    return Array.from($('#lines').children, row => {
      const [account,d,c] = row.children
      return {code:account.value, debit:d.value.trim(), credit:c.value.trim()}
    })
  }

  function update() {
    let d = 0n, c = 0n
    for (const line of lines()) {
      for (const side of ['debit','credit']) {
        const raw = line[side]
        if (!raw) continue
        if (!/^[0-9]{1,10}([.][0-9]{1,2})?$/.test(raw)) {
          $('#totals').textContent = 'Enter dollars with up to two decimal places.'
          return
        }
        const [whole, part=''] = raw.split('.')
        const cents = BigInt(whole + part.padEnd(2,'0'))
        if (side === 'debit') d += cents
        else c += cents
      }
    }
    $('#totals').textContent = 'Debit '+money(d)+'  ·  Credit '+money(c)+'  ·  '+(d === c && d ? 'Balanced' : 'Difference '+money(d>c ? d-c : c-d))
  }

  $('#post').onclick = () => {
    const now = new Date()
    const today = new Date(now - now.getTimezoneOffset()*60000).toISOString().slice(0,10)
    form.dataset.token = crypto.randomUUID()
    openPanel('New journal entry','<label>Date<input type="date" required name="date" value="'+today+'"></label>'
      + '<label>Description<input required maxlength="200" name="description" placeholder="What happened?"></label>'
      + '<div class="line"><b>Account</b><b>Debit</b><b>Credit</b></div><div id="lines"></div>'
      + '<button type="button" id="add">+ Add line</button><p id="totals" aria-live="polite"></p>'
      + '<details id="payroll"><summary>Fill in from Payroll</summary><label>Journal for Ledger, the file from Payroll<input type="file" accept=".csv,text/csv"></label><p role="status"></p></details>', 'Post entry')
    $('#payroll input').onchange = event => fillPayroll(event.target)
    $('#add').onclick = () => { addLine(); globalThis.suiteDrafts?.save() }
    $('#lines').oninput = update
    addLine()
    addLine()
  }
  // The entry is only filled in here. Somebody checks it and posts it like any other.
  async function fillPayroll(input) {
    const file = input.files[0], said = $('#payroll p'), button = form.querySelector('footer .primary')
    if (!file) return
    $('#error').textContent = said.textContent = ''
    button.disabled = true
    try {
      if (file.size > 50000) throw Error('This isn’t a journal file for Ledger. In Payroll, open the approved payroll and choose Journal for Ledger.')
      const response = await fetch('payroll/file',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({file:await file.text()})})
      const found = await response.json()
      if (!response.ok) throw Error(found)
      if (!input.isConnected) return
      form.dataset.token = found.request_id
      form.elements.date.value = found.date
      form.elements.description.value = found.description
      $('#lines').replaceChildren()
      for (const line of found.lines) {
        addLine()
        const [account,debit,credit] = $('#lines').lastElementChild.children
        if (names.has(line.code)) account.value = line.code
        debit.value = line.debit
        credit.value = line.credit
      }
      update()
      said.textContent = 'Filled in. Check it against the payroll, then post it.'
        + (found.missing.length ? ' Choose an account where it is blank. Ledger has no ' + found.missing.map(a => a.code+' '+a.name).join(' or ') + '.' : '')
      globalThis.suiteDrafts?.save()
    } catch (error) {
      if (!input.isConnected) return
      input.value = ''
      $('#error').textContent = error instanceof TypeError ? 'Could not read the file. Check your connection and try again.' : error.message
    } finally {
      button.disabled = false
    }
  }
  function reverseEntry(id) {
    const e = books.entries.find(e => e.id === id), now = new Date(), today = new Date(now-now.getTimezoneOffset()*60000).toISOString().slice(0,10)
    form.dataset.token = crypto.randomUUID()
    openPanel('Reverse entry #'+id,'<p><b>'+dayLabel(e.day)+'</b> '+escapeText(e.memo)+'</p><p>Use this for a mistake. Ledger adds a second entry that cancels this one, and both stay in the journal. Then post the correct entry.</p>'
      + '<label>Date of the reversal<input type="date" name="date" id="reverseDate" data-entry-id="'+id+'" required min="'+e.day+'" max="'+(e.day > today ? e.day : today)+'" value="'+(e.day > (books.closed || '') ? e.day : today)+'"></label>','Reverse entry')
  }
  $('#create').onclick = () => openPanel('Add account',
    '<label>Code<input required name="code" pattern="[0-9]{3,8}" placeholder="3–8 digits"></label>'
    + '<label>Account name<input required name="name" maxlength="80"></label>'
    + '<label>Type<select name="kind" required><option value="">Choose type</option>'+options(books.types)+'</select></label>', 'Save account')
  $('#exportBooks').onclick = async event => {
    const button = event.target, {company} = document.documentElement.dataset, now = new Date()
    button.disabled = true
    $('#status').textContent = ''
    try {
      const response = await fetch('export',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})
      if (!response.ok) throw Error(await response.json())
      const a = document.createElement('a')
      a.download = ['Books',company,new Date(now-now.getTimezoneOffset()*60000).toISOString().slice(0,10)].filter(Boolean).join(' ').replace(/[\\/:*?"<>|]/g,'-')+'.zip'
      a.href = URL.createObjectURL(await response.blob())
      a.click()
      setTimeout(() => URL.revokeObjectURL(a.href),30000)
    } catch (error) {
      $('#status').textContent = 'Could not export the books. '+(error instanceof TypeError ? 'Check your connection and try again.' : error.message)
    } finally { button.disabled = false }
  }
  $('#pdf').onclick = () => exportReport('pdf')
  $('#csv').onclick = () => exportReport('csv')
  $('#closeBooks').onclick = () => {
    const now = new Date(), lastMonth = new Date(Date.UTC(now.getFullYear(),now.getMonth(),0)).toISOString().slice(0,10)
    const closed = books.closed
    openPanel('Close books','<p>'+(closed ? 'The books are closed through <b>'+dayLabel(closed)+'</b>. Choose a later date to close more, or an earlier one to reopen what came after it.'
        : 'Closing keeps finished months from changing, for example after you file taxes. Reconcile your bank accounts and check your reports first.')+'</p>'
      + '<label>Close through<input type="date" name="through" id="through" required value="'+(closed > lastMonth ? closed : lastMonth)+'"></label>'
      + '<p>Entries, invoices, bills and payments dated on or before this day will be refused. You can reopen the books at any time, and the change history records it.</p>','Close books')
    // Last, because pressing Enter in the date uses the form's first button.
    if (closed) form.querySelector('footer').insertAdjacentHTML('beforeend',' <button id="reopen" formnovalidate>Reopen all</button>')
  }
  $('#roles').onclick = () => {
    const controls = books.accounts.map(a => {
      const choices = ['Operating','Investing','Financing','Review']
      if (a.kind === 'Asset' && a.code !== '1100') choices.unshift('Cash')
      return '<label class="role">'+a.code+' · '+names.get(a.code)+'<select name="'+a.code+'">'+
        choices.map(v => '<option'+(a.role === v ? ' selected' : '')+'>'+v+'</option>').join('')+'</select></label>'
    })
    openPanel('Cash flow classifications','<p>Choose Cash for bank and cash accounts. Other categories describe cash received or paid against that account. Changes apply to all periods.</p><div id="flowRoles">'+controls.join('')+'</div>', 'Save classifications')
  }
  modal.addEventListener('click', event => {
    const code = event.target.closest("button")?.dataset.code
    if (code) {
      event.preventDefault()
      openPanel(code+' · '+books.accounts.find(a => a.code === code).name,
        '<p>'+describe(periods[page])+'</p>'+batch(code))
    }
  })
  $('#close').onclick = () => modal.close()
  $('#view').onclick = event => {
    const id = event.target.closest('button')?.dataset.entry
    if (id) return showEntry(id)
    const code = event.target.closest("button")?.dataset.code
    if (code) {
      const title = code+' · '+books.accounts.find(a => a.code === code).name
      openPanel(title, '<p>'+describe(periods[page])+'</p>'+batch(code))
    }
    if (event.target.id === 'earnings') {
      openPanel('Cumulative earnings', '<p>'+describe(periods[page])+'</p>'+statement(financialRows(4,report)))
    }
  }
  form.onsubmit = async event => {
    event.preventDefault()
    const entry = !!$('#lines')
    const payload = Object.fromEntries(new FormData(form))
    if (event.submitter.id === 'reopen') payload.through = null
    const reverse = $('#reverseDate')
    if (reverse) Object.assign(payload, {entry:Number(reverse.dataset.entryId), request_id:form.dataset.token})
    if (entry) Object.assign(payload, {lines:lines(), request_id:form.dataset.token})
    event.submitter.disabled = true
    try {
      const response = await fetch(entry ? 'entries' : reverse ? 'reverse' : $('#flowRoles') ? 'flows' : $('#through') ? 'close' : 'accounts', {
        method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)
      })
      if (!response.ok) {
        $('#error').textContent = await response.json()
        return
      }
      globalThis.suiteDrafts?.discard()
      modal.close()
      $('#query').value = $('#find').value = ''
      if (entry && page !== 6) {
        page = 1
        periods[1] = presetDates('All dates')
      }
      await load()
    } catch {
      $('#error').textContent = 'Save unconfirmed. Reload and check your books before retrying.'
    } finally {
      event.submitter.disabled = false
    }
  }
  // On a phone the pages are behind one button. Choosing one folds them away again.
  const menu = $('#menu')
  function fold() {
    if (menu.getAttribute('aria-expanded') === 'false') return
    menu.setAttribute('aria-expanded',false)
    menu.focus()
  }
  menu.onclick = () => menu.getAttribute('aria-expanded') === 'true' ? fold() : menu.setAttribute('aria-expanded',true)
  $('header').onkeydown = event => { if (event.key === 'Escape') fold() }
  document.querySelectorAll('nav button').forEach(button => button.onclick = () => {
    if (books) { page = Number(button.dataset.page); render() }
    fold()
  })
  $('#columns').onchange = render
  $('#preset').onchange = event => {
    const value = event.target.value
    if (value === 'Custom') periods[page].preset = value
    else periods[page] = presetDates(value)
    render()
  }
  for (const key of ['start','end']) {
    $('#'+key).onchange = event => {
      if (!event.target.validity.valid) {
        $('#exports').hidden = true
        download = null
        $('#view').innerHTML = '<p class="empty" role="alert">Enter a valid date.</p>'
        $('#scope').textContent = ''
        return
      }
      periods[page][key] = event.target.value
      periods[page].preset = 'Custom'
      render()
    }
  }
  $('#query').oninput = $('#kind').onchange = $('#find').oninput = render
  document.addEventListener('click', event => {
    const reverse = event.target.closest('[data-reverse]')
    if (reverse) return reverseEntry(Number(reverse.dataset.reverse))
    const button = event.target.closest('[data-more]')
    if (!button) return
    const next = showMore(button)
    next.tabIndex = -1
    next.focus({preventScroll:true})
  })
  // Paper has no button to press, so print everything.
  window.addEventListener('beforeprint', () => document.querySelectorAll('[data-more]').forEach(button => showMore(button,Infinity)))
  load()
}
