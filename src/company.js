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
  who.append(label,link('Settings','settings'),link('All companies','/'))
  document.querySelector('header .bar > span').replaceWith(who)
  document.title = company+' · Ledger'
}
