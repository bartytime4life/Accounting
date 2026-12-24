// Adds the company name and switcher to the books page in the online edition.
{
  const {company,role} = document.documentElement.dataset
  const who = document.createElement('div')
  who.id = 'who'
  const link = (text,href) => {
    const a = document.createElement('a')
    a.textContent = text
    a.href = href
    return a
  }
  const label = document.createElement('span')
  label.textContent = company+' · USD'+(role === 'accountant' ? ' · Read-only' : '')
  const help = link('Help','/help')
  help.id = 'help'
  help.target = '_blank'
  who.append(label,link('Settings','settings'),link('All companies','/'),help)
  document.querySelector('header .bar > span').replaceWith(who)
  document.title = company+' · Ledger'
}

// A new company starts with one question.
if (location.hash === '#welcome') document.addEventListener('booksready',() => {
  history.replaceState(null,'',location.pathname)
  const dialog = document.createElement('dialog')
  dialog.innerHTML = `<h2>Your books are ready</h2>
    <p>Is this business already running with records somewhere else?</p>
    <div class="actions"><button class="primary" id="fetch">Import from other software</button><button id="bring">Enter opening balances</button><button id="zero">Start from zero</button></div>
    <p>You can do any of these later from Chart of accounts.</p>`
  document.body.append(dialog)
  dialog.onclick = event => {
    if (!event.target.closest('button')) return
    dialog.close()
    if (event.target.id === 'fetch') document.querySelector('#import').click()
    if (event.target.id === 'bring') document.querySelector('#opening').click()
  }
  dialog.onclose = () => dialog.remove()
  dialog.showModal()
},{once:true})
