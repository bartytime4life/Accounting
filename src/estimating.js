function estimateStatus(e,today) {
  return e.document ? 'Invoiced' : e.declined ? 'Declined' : e.expires && e.expires < today ? 'Expired' : 'Open'
}

// The list of estimates and what can be done with each. The billing screen handles the buttons.
function estimateList({escapeText:esc,money,table,books,today,readOnly,mail,emailed}) {
  const numbers = new Map(books.documents.map(d => [d.id,d.number]))
  const rows = books.estimates.map(e => {
    const status = estimateStatus(e,today)
    const change = readOnly || e.document ? '' : e.declined ? `<button data-reopen="${e.id}">Reopen</button>`
      : `<button data-invoice="${e.id}">Make invoice</button><button data-revise="${e.id}">Edit</button><button data-decline="${e.id}">Declined</button>${mail ? `<button data-email="${e.id}" data-email-kind="estimate">Email</button>` : ''}`
    return `<tr><td>${esc(e.number)}</td><td>${esc(e.party)}<small>${esc(e.items[0].description)}${e.items.length > 1 ? ` and ${e.items.length-1} more` : ''}</small></td>
      <td>${dayLabel(e.day)}${e.expires ? `<small>Valid until ${dayLabel(e.expires)}</small>` : ''}${emailed?.('estimate',e.id) ?? ''}</td>
      <td class="tag"><span class="${status}">${status}</span>${e.document ? `<small><button class="link" data-detail="${e.document}">Invoice ${esc(numbers.get(e.document))}</button></small>` : ''}</td>
      <td class="main">${money(BigInt(e.total))}</td><td><div class="actions">${change}<button data-estimate-pdf="${e.id}">↓ PDF</button></div></td></tr>`
  }).join('')
  return rows ? table(['Estimate','Customer','Date','Status','Total',''],rows,'cards')+'<p id="listError" role="alert"></p>'
    : `<p class="empty">No estimates yet. An estimate tells a customer what work would cost. It doesn't change your books until you make it an invoice.</p>`
}
if (typeof module !== 'undefined') module.exports = {estimateStatus,estimateList}
