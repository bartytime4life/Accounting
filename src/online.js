const page = document.querySelector('#page'), who = document.querySelector('#who')
const esc = text => String(text ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'})[c])
const secret = location.hash.slice(1), mail = document.documentElement.dataset.mail
const roles = {owner:'Owner',bookkeeper:'Bookkeeper',accountant:'Accountant (read-only)'}
const roleOptions = chosen => Object.entries(roles).map(([k,v]) =>
  `<option value="${k}" ${k === chosen ? 'selected' : ''}>${v}</option>`).join('')
const kinds = {sole:'Sole owner or single-member LLC',partnership:'Partnership or multi-member LLC',
  corporation:'Corporation (C or S)',nonprofit:'Nonprofit'}
const options = list => Object.entries(list).map(([k,v]) => `<option value="${k}">${v}</option>`).join('')
const when = text => new Date(text.replace(' ','T')+'Z').toLocaleString('en-US',{dateStyle:'medium',timeStyle:'short'})
const input = (label,name,type='text',more='') => `<label>${label}<input name="${name}" type="${type}" required ${more}></label>`
const newPassword = label => input(label,'password','password','minlength="12" maxlength="200" autocomplete="new-password"')
const card = (body,narrow='') => `<section class="card ${narrow}">${body}<p role="alert" id="error"></p></section>`

async function call(url,data) {
  const response = await fetch(url,data === undefined ? {} : {method:'POST',
    headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
  const result = await response.json()
  if (response.status === 401 && !['/login','/signup','/invite','/forgot','/reset'].includes(location.pathname)) location.href = '/login'
  if (!response.ok) throw Error(result)
  return result
}

function fail(error,near=page) {
  const alert = near.querySelector('[role=alert]') || page.querySelector('[role=alert]')
  if (alert) alert.textContent = error instanceof TypeError ? 'Could not reach Ledger. Reload and check before retrying.' : error.message
}

function submit(form,send) {
  form.onsubmit = async event => {
    event.preventDefault()
    const near = form.closest('section'), button = form.querySelector('.primary')
    near.querySelector('[role=alert]').textContent = ''
    button.disabled = true
    try { await send(Object.fromEntries(new FormData(form)),form) }
    catch (error) { fail(error,near) }
    finally { button.disabled = false }
  }
}

function signIn() {
  page.innerHTML = card(`<h1>Sign in</h1><form>${input('Email','email','email','autocomplete="username"')}
    ${input('Password','password','password','autocomplete="current-password"')}
    <label id="codeLabel" hidden>Code from your authenticator app, or a recovery code
      <input name="code" autocomplete="one-time-code" maxlength="40"></label>
    <button class="primary">Sign in</button></form>
    <p>New to Ledger? <a href="/signup${secret ? '#'+esc(secret) : ''}">Create an account</a></p>
    <p class="note">Forgot your password? ${mail ? '<a href="/forgot">Reset it by email</a>' : 'Ask whoever runs this Ledger site for a reset link.'}</p>`,'narrow')
  submit(page.querySelector('form'), async data => {
    const result = await call('/auth/login',data)
    if (result.code) {
      const label = page.querySelector('#codeLabel')
      label.hidden = false
      label.firstElementChild.required = true
      label.firstElementChild.focus()
      return
    }
    location.href = secret ? '/invite#'+secret : '/'
  })
}

function signUp() {
  page.innerHTML = card(`<h1>Create your account</h1><form>${input('Your name','name','text','maxlength="80" autocomplete="name"')}
    ${input('Email','email','email','autocomplete="username"')}${newPassword('Password (12 or more characters)')}
    <button class="primary">Create account</button></form>
    <p>Already have an account? <a href="/login${secret ? '#'+esc(secret) : ''}">Sign in</a></p>`,'narrow')
  submit(page.querySelector('form'), async data => {
    await call('/auth/signup',{...data,invite:secret})
    location.href = secret ? '/invite#'+secret : '/'
  })
}

async function invitation() {
  page.innerHTML = card('<h1>Invitation</h1>','narrow')
  const info = await call('/auth/invitation',{token:secret})
  page.innerHTML = card(`<h1>Join ${esc(info.company)}</h1><p>You're invited as <b>${roles[info.role]}</b>.</p>` + (info.email ?
    `<form><p>Signed in as ${esc(info.email)}.</p><button class="primary">Join company</button></form>` :
    `<p><a href="/signup#${esc(secret)}">Create an account</a> or <a href="/login#${esc(secret)}">sign in</a> to accept.</p>`),'narrow')
  if (info.email) submit(page.querySelector('form'), async () => {
    location.href = '/c/'+await call('/auth/accept',{token:secret})+'/'
  })
}

function forgot() {
  page.innerHTML = card(`<h1>Reset your password</h1><p>Ledger will email you a link to choose a new one.</p><form>${input('Email','email','email','autocomplete="username"')}
    <button class="primary">Email me a link</button></form><p><a href="/login">Back to sign in</a></p>`,'narrow')
  submit(page.querySelector('form'), async data => {
    await call('/auth/forgot',data)
    page.innerHTML = card(`<h1>Check your email</h1><p>If ${esc(data.email)} has a Ledger account, a link is on its way. It works for one hour.</p>
      <p class="note">Nothing after a few minutes? Check your spam folder, or ask whoever runs this Ledger site.</p><p><a href="/login">Back to sign in</a></p>`,'narrow')
  })
}

function reset() {
  page.innerHTML = card(`<h1>Choose a new password</h1><form>${newPassword('New password (12 or more characters)')}
    <button class="primary">Save password</button></form>`,'narrow')
  submit(page.querySelector('form'), async data => {
    await call('/auth/reset',{...data,token:secret})
    location.href = '/login'
  })
}

function signOut() {
  who.insertAdjacentHTML('beforeend','<a href="/help#people" target="_blank">Help</a><button id="out">Sign out</button>')
  who.querySelector('#out').onclick = async () => {
    try {
      await call('/auth/logout',{})
      location.href = '/login'
    } catch (error) { fail(error) }
  }
}

function twoStep(me) {
  const box = page.querySelector('#twoStep'), alert = '<p role="alert"></p>'
  const code = '<label>6-digit code<input name="code" required autocomplete="one-time-code" maxlength="40"></label>'
  const password = input('Current password','password','password','autocomplete="current-password"')
  if (me.two_step) {
    box.innerHTML = `<h2>Two-step sign-in is on</h2><p>Ledger asks for a code from your authenticator app when you sign in.</p>
      <details><summary>Turn it off</summary><form><div class="fields">${password}${code.replace('6-digit code','Code or recovery code')}
      <button class="primary">Turn off</button></div></form></details>${alert}`
    submit(box.querySelector('form'), async data => { await call('/auth/two-step/stop',data); await home() })
    return
  }
  const needed = me.companies.some(c => c.two_step)
  box.innerHTML = `<h2>Turn on two-step sign-in</h2><p>${needed ? '<b>One of your companies requires this before you can open its books.</b> ' : ''}
    Protect your books with a code from your phone as well as your password. You need an authenticator app, such as Google Authenticator, Microsoft Authenticator or 1Password.</p>
    <form><div class="fields">${password}<button class="primary">Set up</button></div></form>${alert}`
  if (location.hash === '#two-step') box.scrollIntoView()
  submit(box.querySelector('form'), async data => {
    const {secret,squares} = await call('/auth/two-step/start',data), size = squares.length+8
    const path = squares.flatMap((row,y) => [...row].map((dark,x) => dark === '1' ? `M${x+4} ${y+4}h1v1h-1z` : '')).join('')
    box.innerHTML = `<h2>Scan this with your authenticator app</h2><div class="setup">
      <svg viewBox="0 0 ${size} ${size}" role="img" aria-label="QR code for your authenticator app"><rect width="${size}" height="${size}" fill="#fff"/><path d="${path}"/></svg>
      <div><p>Can't scan it? Enter this key in the app: <code>${secret.match(/.{4}/g).join(' ')}</code></p>
      <form>${code}<button class="primary">Turn on</button></form>${alert}</div></div>`
    submit(box.querySelector('form'), async data => {
      const codes = await call('/auth/two-step/finish',data)
      box.innerHTML = `<h2>Save your recovery codes</h2><p>Two-step sign-in is on. If you lose your phone, each of these codes signs you in once. Keep them somewhere safe, because they won't be shown again.</p>
        <pre class="codes">${codes.join('\n')}</pre><button class="primary">I saved them</button>`
      box.querySelector('button').onclick = () => home().catch(fail)
    })
  })
}

async function home() {
  const me = await call('/me')
  who.innerHTML = `<span>${esc(me.name)}</span>`
  signOut()
  page.innerHTML = card(`<h1>Your companies</h1>${me.companies.map(c =>
    `<div class="pick"><a href="/c/${c.id}/">${esc(c.name)}</a><span class="note">${roles[c.role]}</span></div>`).join('')
    || '<p>Add your first company to open its books. Accepting an invitation adds a company here too.</p>'}`) +
    card(`<h2>Add a company</h2><form id="add">${input('Company name','name','text','maxlength="100"')}
      <div class="fields"><label>Type of business<select name="kind" required><option value="">Choose a type</option>${options(kinds)}</select></label>
      <label>What it provides<select name="sells" required><option value="">Choose one</option>${options({services:'Services',goods:'Products',both:'Products and services'})}</select></label></div>
      <label id="partners" hidden>Partners, one on each line<textarea name="partners" rows="3"></textarea></label>
      <p class="note">This chooses your starter accounts. You can add accounts later. The type here doesn't affect how you're taxed.</p>
      <button class="primary">Create books</button></form>`) +
    `<section class="card" id="twoStep"></section>`+
    card(`<h2>Change your password</h2><form id="password"><div class="fields">
      ${input('Current password','current','password','autocomplete="current-password"')}${newPassword('New password')}
      <button class="primary">Change password</button></div></form><p class="good" role="status"></p>`)
  twoStep(me)
  submit(page.querySelector('#add'), async data => {
    const partners = data.partners.split('\n').map(p => p.trim()).filter(Boolean)
    location.href = '/c/'+await call('/companies',{...data,partners})+'/#welcome'
  })
  page.querySelector('#add [name=kind]').onchange = event => {
    const label = page.querySelector('#partners'), show = event.target.value === 'partnership'
    label.hidden = !show
    label.firstElementChild.required = show
  }
  submit(page.querySelector('#password'), async (data,form) => {
    await call('/auth/password',data)
    form.reset()
    page.querySelector('[role=status]').textContent = 'Password changed. Other devices were signed out.'
  })
}

const actions = {
  '/companies':'Created the company','/entries':'Posted a journal entry','/accounts':'Added an account',
  '/flows':'Classified accounts for cash flow','/documents':'Posted an invoice or bill','/payments':'Recorded a payment',
  '/credits':'Credited an invoice or bill','/shipments/close':'Closed a shipment without an invoice or credit','/jobs':'Changed a job, or what is on it','/email':'Emailed a customer','/reverse':'Reversed a payment or entry',
  '/export':'Downloaded all the books as spreadsheets',
  '/import':'Imported accounts and contacts','/connect/read':'Read another accounting system',
  '/close':'Closed the books through a date','/close/reopen':'Reopened the books',
  '/opening':'Entered opening balances','/opening/undo':'Undid opening balances',
  '/estimates':'Saved an estimate','/receipts':'Attached a file','/receipts/remove':'Removed an attached file',
  '/repeats/start':'Set up a repeating invoice or bill','/repeats/post':'Posted repeating invoices or bills',
  '/repeats/skip':'Skipped a repeating invoice or bill','/repeats/stop':'Stopped a repeating invoice or bill',
  '/budgets':'Saved a budget','/budgets/remove':'Removed a budget',
  '/letterhead':'Changed the business details on invoices',
  '/contacts':'Saved a customer or vendor','/tax-rates':'Changed sales tax rates','/void':'Voided an invoice or bill',
  '/upgrade':'Updated these books for a new version of Ledger',
  '/bank/import':'Imported a bank statement','/bank/match':'Matched a bank transaction','/bank/undo':'Undid a bank match',
  '/bank/sort':'Sorted bank transactions into accounts','/bank/opening':'Changed an opening item','/bank/finish':'Finished a reconciliation','/bank/reopen':'Reopened a reconciliation',
  '/bank/discard':'Discarded a statement draft','/team/invite':'Invited','/team/cancel':'Cancelled an invitation',
  '/team/email':'Emailed an invitation','/team/join':'Joined the company','/team/role':'Changed a role','/team/remove':'Removed access',
  '/team/two-step':'Changed the two-step sign-in rule','/purchasing/connect':'Changed reading orders from Purchasing Manager','/shipping/connect':'Changed sharing with Shipping & Receiving','/shipping/numbers':'Gave customers a shared number','/backups/create':'Made a backup','/backups/download':'Downloaded a backup','/backups/restore':'Restored a backup'
}

function change(group) {
  const parsed = group.rows.map(r => ({...r,data:r.item === 'company' ? null : JSON.parse(r.new || r.old)}))
  const journal = parsed.find(r => r.item === 'journal')?.data
  const event = parsed.find(r => r.item === 'company')
  const account = group.action === '/accounts' && parsed[0]?.data
  const label = text => text.replace(/^(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)(\d\d).*-(daily|manual|safety)\.sqlite3$/,
    (_,y,m,d,h,min,sec) => 'copy from '+when(`${y}-${m}-${d} ${h}:${min}:${sec}`))
  const contact = group.action === '/contacts' && parsed[0]?.data
  const text = journal ? `#${journal.id} · ${journal.memo}` : event ? (group.action === '/backups/restore' ? [event.new] : [event.old,event.new]).filter(Boolean).map(label).join(' → ') :
    account ? account.code+' · '+account.name : contact ? contact.name : ''
  const detail = group.rows.map(r => r.item === 'company' ? '' : r.item+' '+r.change.toLowerCase()+
    (r.old ? '\n  before '+r.old : '')+(r.new ? '\n  after  '+r.new : '')).filter(Boolean).join('\n')
  const line = `<b>${esc(actions[group.action] || group.action)}</b> ${esc(text)}<br><span class="note">${esc(group.actor)} · ${when(group.at)}</span>`
  return detail ? `<details class="changes"><summary>${line}</summary><pre>${esc(detail)}${group.total > group.rows.length ?
    '\n…and '+(group.total-group.rows.length)+' more rows' : ''}</pre></details>` : `<div class="changes">${line}</div>`
}

async function settings() {
  const base = location.pathname.replace(/settings$/,'')
  const data = await call(base+'settings/data'), owner = data.role === 'owner'
  document.title = data.name+' settings · Ledger'
  who.innerHTML = `<span>${esc(data.name)}</span><a href="${base}">Back to books</a><a href="/">All companies</a>`
  signOut()
  const people = data.members.map(m => `<tr><td>${esc(m.name)}${m.id === data.me ? ' (you)' : ''}</td><td>${esc(m.email)}${m.two_step ? '' : '<br><span class="note">Two-step sign-in is off</span>'}</td>
    <td>${owner ? `<select data-role-for="${m.id}" aria-label="Role for ${esc(m.name)}">${roleOptions(m.role)}</select>` : roles[m.role]}</td>
    <td>${owner ? `<button data-remove="${m.id}" data-name="${esc(m.name)}">Remove</button>` : ''}</td></tr>`).join('')
  const open = data.invites.map(i => `<tr><td>${esc(i.label)}</td><td>Invitation open until
    ${new Date(i.expires*1000).toLocaleDateString('en-US',{dateStyle:'medium'})}</td><td>${roles[i.role]}</td>
    <td>${owner ? `<button data-cancel="${i.id}">Cancel</button>` : ''}</td></tr>`).join('')
  const copies = {daily:'Automatic',manual:'Manual',safety:'Before a restore'}
  page.innerHTML = card(`${data.kind ? `<p class="note">${esc(data.name)} · ${kinds[data.kind]}</p>` : ''}<h1>People</h1><div class="scroll"><table class="slim named"><thead><tr><th>Name</th><th>Email</th><th>Role</th><th></th></tr></thead>
      <tbody>${people}${open}</tbody></table></div>
      ${owner ? `<form id="invite"><div class="fields">${input('Invite someone (name or email)','label','text','maxlength="100"')}
      <label>Role<select name="role">${roleOptions('bookkeeper')}</select></label><button class="primary">${mail ? 'Invite' : 'Create link'}</button></div></form>
      ${mail ? '<p class="note">Enter an email address to have Ledger send the link. With a name, you send it yourself.</p>' : ''}
      <div id="link"></div>
      <label class="tick"><input type="checkbox" id="requireTwoStep" ${data.two_step ? 'checked' : ''}>Require two-step sign-in for everyone in this company</label>` : ''}
      <p class="note">Owners manage people and backups. Bookkeepers record and reconcile. Accountants can view and export everything but change nothing.</p>`) +
    (owner ? card(`<h2>Backups</h2><p class="note">Ledger backs up automatically each day that the books change and checks that every copy opens and balances.</p>
      ${data.backup_error ? `<p class="warning">Automatic backups have stopped. ${esc(data.backup_error)}</p>` : ''}
      ${data.backup_warning ? `<p class="warning">Backups are still being made, but without these attached files:<br>${data.backup_warning.split('\n').slice(0,10).map(esc).join('<br>')}${
        data.backup_warning.split('\n').length > 10 ? '<br>and more' : ''}</p>` : ''}
      <button id="backup">Back up now</button><div class="scroll"><table class="slim named"><tbody>${data.backups.map(b => `<tr><td>${when(b.at)}</td><td>${copies[b.kind]}</td>
      <td><a href="${base}backups/${b.name}">Download</a></td><td><button data-restore="${b.name}" data-at="${esc(when(b.at))}">Restore</button></td></tr>`).join('')}</tbody></table></div>
      ${data.backups.length ? '' : '<p>No backups yet.</p>'}`) : '') +
    (owner && data.purchasing ? card(`<h2>Purchasing Manager</h2><p>${data.purchasing.connected ? 'Orders from Purchasing Manager show under <b>Bills → Orders</b>. Everyone with access to this company can see them. Purchasing Manager shows which orders are billed and paid here.'
      : data.purchasing.available ? 'Show orders and deliveries from Purchasing Manager on the Bills page, and enter bills from them.'
      : 'Another company here reads these orders, or there is more than one company. Whoever runs this Ledger site can choose this company.'}</p>
      <p class="note">Shared files for site ${esc(data.purchasing.site)}. Ledger never changes Purchasing Manager's files. It shares only bills for those orders, their payments, and budgets you choose to share.</p>
      ${data.purchasing.connected && data.purchasing.error ? `<p class="warning">Bills, payments and budgets are not being shared: ${esc(data.purchasing.error)}</p>` : ''}
      ${data.purchasing.connected ? '<button id="orders" data-on="">Stop reading orders</button>' : data.purchasing.available ? '<button id="orders" data-on="1">Read orders</button>' : ''}`) : '') +
    (owner && data.shipping ? card(`<h2>Shipping &amp; Receiving</h2><p>${data.shipping.connected ? 'Shipments show under <b>Invoices → Shipments</b>. Everyone with access to this company can see them.'
      : data.shipping.available ? 'Show what was shipped to customers on the Invoices page, and create invoices from it.'
      : 'Another company here is connected, or there is more than one company. Whoever runs this Ledger site can choose this company.'}</p>
      <p class="note">Shared files for site ${esc(data.shipping.site)}. ${data.shipping.connected ? 'The name, address and payment terms of every customer are in the shared folder.' : 'Turning this on puts the name, address and payment terms of every customer in the shared folder.'} Anyone who can open that folder can read them. Balances, emails and phone numbers are not shared.</p>
      ${data.shipping.connected && data.shipping.error ? `<p class="warning">${esc(data.shipping.error)}</p>` : ''}
      ${data.shipping.connected ? '<p class="note">Stopping ends new updates. Customers already shared stay in the folder.</p><button id="shipments" data-on="">Stop sharing</button>' : data.shipping.available ? '<button id="shipments" data-on="1">Share customers and read shipments</button>' : ''}`) : '') +
    card('<h2>Change history</h2><div id="history"></div><button id="older" hidden>Show older changes</button>')
  let last = null
  async function more() {
    const groups = await call(base+'history',{before:last})
    page.querySelector('#history').insertAdjacentHTML('beforeend',groups.map(change).join(''))
    if (groups.length) last = groups.at(-1).id
    page.querySelector('#older').hidden = groups.length < 50
  }
  const act = async (element,url,body,question) => {
    if (question && !confirm(question)) return settings()
    element.disabled = true
    try {
      await call(base+url,body)
      await settings()
    } catch (error) {
      fail(error,element.closest('section'))
      element.disabled = false
      if (element.type === 'checkbox') element.checked = !element.checked
    }
  }
  page.querySelector('#older').onclick = event => more().catch(error => fail(error,event.target.closest('section')))
  page.onchange = event => {
    const id = event.target.dataset.roleFor
    if (event.target.id === 'requireTwoStep') act(event.target,'team/two-step',{required:event.target.checked})
    if (id) act(event.target,'team/role',{id:Number(id),role:event.target.value})
  }
  page.onclick = event => {
    const button = event.target.closest('button')
    if (!button) return
    const {remove,cancel,restore,name,at} = button.dataset
    if (remove) act(button,'team/remove',{id:Number(remove)},`Remove ${name}'s access to ${data.name}? Their past entries stay.`)
    if (cancel) act(button,'team/cancel',{id:Number(cancel)})
    if (restore) act(button,'backups/restore',{name:restore},
      `Return the books to ${at}? Everything recorded since then leaves the books. Ledger saves a copy of the current books first.`)
    if (button.id === 'orders') act(button,'purchasing/connect',{on:!!button.dataset.on})
    if (button.id === 'shipments') act(button,'shipping/connect',{on:!!button.dataset.on})
    if (button.id === 'backup') act(button,'backups/create',{})
  }
  if (owner) submit(page.querySelector('#invite'), async (fields,form) => {
    const link = await call(base+'team/invite',fields)
    form.reset()
    let sent = ''
    if (mail && /^\S+@\S+\.\S+$/.test(fields.label.trim())) {
      try {
        await call(base+'team/email',{to:fields.label,token:link.split('#')[1]})
        sent = `Emailed to ${esc(fields.label)}. You can also send this link yourself.`
      } catch (error) { sent = `The link wasn't emailed. ${error instanceof TypeError ? 'Could not reach Ledger.' : esc(error.message)} Send it to ${esc(fields.label)} yourself.` }
    }
    page.querySelector('#link').innerHTML = `<p>${sent || `Send this link to ${esc(fields.label)}.`} It works once and expires in 7 days.</p>
      <div class="copy"><input readonly aria-label="Invitation link" value="${esc(link)}"><button type="button">Copy</button></div>`
    const copy = page.querySelector('.copy')
    copy.querySelector('button').onclick = async event => {
      copy.querySelector('input').select()
      await navigator.clipboard.writeText(link)
      event.target.textContent = 'Copied'
    }
  })
  await more()
}

const pages = {'/login':signIn,'/signup':signUp,'/invite':invitation,'/forgot':forgot,'/reset':reset,'/':home}
Promise.resolve((pages[location.pathname] || settings)()).catch(fail)
