const $ = selector => document.querySelector(selector)
const form = $('#editor'), modal = $('#modal')
let books, names, page = 0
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
  const entries = books.entries.filter(e => !code || e.lines.some(l => l.code === code))
  return entries.map(e => {
    const rows = e.lines.map(l => '<tr><td>'+l.code+'</td><td>'+names.get(l.code)+'</td>'+sides(BigInt(l.cents))+'</tr>').join('')
    return '<article><b>#'+e.id+' · '+e.day+'</b> '+escapeText(e.memo)+table(['Code','Account','Debit','Credit'],rows)+'</article>'
  }).join('') || '<p class="empty">No entries yet. Use New entry to record a transaction.</p>'
}

function render() {
  const trial = page === 2
  document.querySelectorAll('nav button').forEach((button,i) => {
    button.classList.toggle('active', i === page)
    if (i === page) $('h1').textContent = button.textContent
  })
  $('#filters').hidden = page !== 0
  $('#create').hidden = page !== 0
  if (page === 1) {
    $('#view').innerHTML = historyRows()
    return
  }
  const query = $('#query').value.trim().toLowerCase()
  const accounts = books.accounts.filter(a => trial || ((!$('#kind').value || a.kind === $('#kind').value)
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
  modal.showModal()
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
$('#close').onclick = () => modal.close()
$('#view').onclick = event => {
  const code = event.target.dataset.code
  if (code) openPanel(code+' · '+books.accounts.find(a => a.code === code).name, historyRows(code))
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
    if (entry) page = 1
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
$('#query').oninput = $('#kind').onchange = render
load()
