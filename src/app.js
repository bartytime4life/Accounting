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

if (typeof module !== 'undefined') module.exports = {buildReport, presetDates}
else startLedger()

function startLedger() {
  const ranges = ['Year to date','Month to date','Last month','Last year','All dates','Custom']
  const cutoffs = ['Today','Last month end','Last year end','All dates','Custom']
  const periods = [null, presetDates('All dates'), presetDates('Today'), presetDates('Today'), presetDates('Year to date')]

  function describe(period) {
    if (!period || (!period.start && !period.end)) return 'All dates'
    const format = day => new Date(day+'T00:00:00Z').toLocaleDateString('en-US',
      {year:'numeric', month:'short', day:'numeric', timeZone:'UTC'})
    if (!period.start) return 'Through '+format(period.end)
    return 'From '+format(period.start)+(period.end ? ' through '+format(period.end) : ' onward')
  }

  function statement(balanceSheet) {
    const signed = n => n < 0n ? '('+money(-n)+')' : money(n)
    const line = (label,n,style='') => '<tr class="'+style+'"><th scope="row">'+label+'</th><td>'+signed(n)+'</td></tr>'
    const section = (kind,label,extra='') => {
      const rows = report.accounts.filter(a => a.kind === kind).map(a =>
        line('<button type="button" class="link" data-code="'+a.code+'"><small>'+a.code+'</small>'+names.get(a.code)+'</button>',a.amount))
      return '<tr class="group"><th colspan="2">'+label+'</th></tr>'+rows.join('')+extra+
        line('Total '+label.toLowerCase(),report.totals[kind],'subtotal')
    }
    const {totals, income, difference} = report
    let rows, check = ''
    if (balanceSheet) {
      rows = section('Asset','Assets') + section('Liability','Liabilities')
        + section('Equity','Equity',line('<button type="button" class="link" id="earnings">Cumulative earnings</button>',income))
        + line('Total liabilities and equity',totals.Liability+totals.Equity,'total')
      check = difference === 0n ? '<p class="check">Assets equal liabilities plus equity.</p>'
        : '<p class="check" role="alert">Out of balance by '+signed(difference)+'</p>'
    } else {
      rows = section('Revenue','Revenue') + section('Expense','Expenses')
        + line(income < 0n ? 'Net loss' : 'Net income',income,'total')
    }
    return '<table class="statement"><tbody>'+rows+'</tbody></table>'+check
  }

  const $ = selector => document.querySelector(selector)
  const form = $('#editor'), modal = $('#modal')
  let books, names, report, page = 0
  const escapeText = text => String(text).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
  const money = n => '$' + (n / 100n).toLocaleString('en-US') + '.' + String(n % 100n).padStart(2,'0')
  const sides = n => '<td>' + (n > 0n ? money(n) : '—') + '</td><td>' + (n < 0n ? money(-n) : '—') + '</td>'
  const options = list => list.map(x => '<option>' + escapeText(x) + '</option>').join('')
  const table = (heads, rows) => '<div class="scroll"><table class="' + (heads[2] === 'Debit' ? 'amounts' : '') + '"><thead><tr>' + heads.map(h => '<th>'+h+'</th>').join('') + '</tr></thead><tbody>' + rows + '</tbody></table></div>'
  const total = rows => rows.reduce((sum,n) => n > 0n ? sum+n : sum, 0n)
  const summary = (d,c) => '<tr class="total"><td colspan="2">Total</td><td>'+money(d)+'</td><td>'+money(c)+'</td></tr>'

  async function load() {
    try {
      const response = await fetch('/books')
      if (!response.ok) throw Error()
      books = await response.json()
      names = new Map(books.accounts.map(a => [a.code, escapeText(a.name)]))
      $('#kind').innerHTML = '<option value="">All types</option>' + options(books.types)
      $('#status').textContent = ''
      render()
    } catch {
      $('#status').textContent = 'Unable to refresh books. Check the server and reload before posting.'
    }
  }

  function historyRows(code) {
    const entries = report.entries.filter(e => !code || e.lines.some(l => l.code === code))
    return entries.map(e => {
      const rows = e.lines.map(l => '<tr><td>'+l.code+'</td><td>'+names.get(l.code)+'</td>'+sides(BigInt(l.cents))+'</tr>').join('')
      return '<article><b>#'+e.id+' · '+e.day+'</b> '+escapeText(e.memo)+table(['Code','Account','Debit','Credit'],rows)+'</article>'
    }).join('') || '<p class="empty">No matching entries.</p>'
  }

  function render() {
    const trial = page === 2
    document.querySelectorAll('nav button').forEach((button,i) => {
      button.classList.toggle('active', i === page)
      if (i === page) $('h1').textContent = button.textContent
    })
    $('#filters').hidden = page !== 0
    $('#create').hidden = page !== 0
    const period = periods[page]
    $('#dates').hidden = !period
    if (period) {
      const range = page === 1 || page === 4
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
    if (page === 3 || page === 4) {
      $('#view').innerHTML = statement(page === 3)
      return
    }
    if (page === 1) {
      $('#view').innerHTML = historyRows()
      return
    }
    const query = $('#query').value.trim().toLowerCase()
    const accounts = report.accounts.filter(a => trial || ((!$('#kind').value || a.kind === $('#kind').value)
      && (a.code+' '+a.name).toLowerCase().includes(query)))
    $('#count').textContent = accounts.length + ' accounts'
    let rows = accounts.map(a => {
      const n = BigInt(a.balance)
      const balance = n === 0n ? '$0.00' : n > 0n ? money(n)+' Dr' : money(-n)+' Cr'
      return '<tr><td>'+a.code+'</td><td><button class="link" data-code="'+a.code+'">'+names.get(a.code)+'</button></td>'
        + (trial ? sides(n) : '<td><span class="'+a.kind+'">'+a.kind+'</span></td><td>'+balance+'</td>')+'</tr>'
    }).join('')
    if (trial) {
      const balances = accounts.map(a => BigInt(a.balance))
      rows += summary(total(balances),total(balances.map(n => -n)))
    }
    $('#view').innerHTML = rows ? table(['Code','Account',...(trial ? ['Debit','Credit'] : ['Type','Balance'])],rows)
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
      + '<button type="button" id="add">+ Add line</button><p id="totals" aria-live="polite"></p>', 'Post entry')
    $('#add').onclick = addLine
    $('#lines').oninput = update
    addLine()
    addLine()
  }
  $('#create').onclick = () => openPanel('Add account',
    '<label>Code<input required name="code" pattern="[0-9]{3,8}" placeholder="3–8 digits"></label>'
    + '<label>Account name<input required name="name" maxlength="80"></label>'
    + '<label>Type<select name="kind" required><option value="">Choose type</option>'+options(books.types)+'</select></label>', 'Save account')
  modal.addEventListener('click', event => {
    const code = event.target.dataset.code
    if (code) {
      event.preventDefault()
      openPanel(code+' · '+books.accounts.find(a => a.code === code).name,
        '<p>'+describe(periods[page])+'</p>'+historyRows(code))
    }
  })
  $('#close').onclick = () => modal.close()
  $('#view').onclick = event => {
    const code = event.target.dataset.code
    if (code) {
      const title = code+' · '+books.accounts.find(a => a.code === code).name
      openPanel(title, '<p>'+describe(periods[page])+'</p>'+historyRows(code))
    }
    if (event.target.id === 'earnings') {
      openPanel('Cumulative earnings', '<p>'+describe(periods[page])+'</p>'+statement(false))
    }
  }
  form.onsubmit = async event => {
    event.preventDefault()
    const entry = !!$('#lines')
    const payload = Object.fromEntries(new FormData(form))
    if (entry) Object.assign(payload, {lines:lines(), request_id:form.dataset.token})
    event.submitter.disabled = true
    try {
      const response = await fetch(entry ? '/entries' : '/accounts', {
        method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)
      })
      if (!response.ok) {
        $('#error').textContent = await response.json()
        return
      }
      modal.close()
      $('#query').value = ''
      if (entry) {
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
  document.querySelectorAll('nav button').forEach((button,i) => button.onclick = () => {
    if (books) { page = i; render() }
  })
  $('#preset').onchange = event => {
    const value = event.target.value
    if (value === 'Custom') periods[page].preset = value
    else periods[page] = presetDates(value)
    render()
  }
  for (const key of ['start','end']) {
    $('#'+key).onchange = event => {
      if (!event.target.validity.valid) {
        $('#view').innerHTML = '<p class="empty" role="alert">Enter a valid date.</p>'
        $('#scope').textContent = ''
        return
      }
      periods[page][key] = event.target.value
      periods[page].preset = 'Custom'
      render()
    }
  }
  $('#query').oninput = $('#kind').onchange = render
  load()
}
