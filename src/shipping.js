// Shipments from Shipping & Receiving, shown on the Invoices page. Prices are strings of cents, or null when no price was agreed.
// What to do next about a shipment.
function shipmentStatus(s) {
  if (s.cancelled) return 'Cancelled'
  return s.lines.every(l => l.invoiced >= l.sent) ? 'Invoiced' : s.lines.some(l => l.invoiced) ? 'Partly invoiced' : 'To invoice'
}

// The lines a new invoice starts with: whatever left and isn't on an invoice yet.
function linesToInvoice(s) {
  return s.lines.map(l => ({...l,quantity:l.sent-l.invoiced})).filter(l => l.quantity > 0)
}

// Where an invoice line differs from its shipment. price is null until an amount is entered.
function shippedWarnings(line,quantity,price,money) {
  const notes = [], left = Math.max(0,line.sent-line.invoiced)
  if (quantity > left) notes.push(`Only ${left} shipped and not invoiced yet.`)
  if (line.warning) notes.push(line.warning+' Check the agreed price before posting.')
  else if (line.price === null) notes.push('The sale has no price. Enter the one you agreed.')
  else if (price !== null && price !== BigInt(line.price)) notes.push(`The sale says ${money(BigInt(line.price))} each.`)
  return notes
}

// The list of shipments. The billing screen handles the buttons.
function shipmentList({escapeText:esc,table,shared,filter,query,readOnly}) {
  const problems = shared.problems.map(p => `<p class="warning">${esc(p)}</p>`).join('')
  const rank = ['Cancelled','Partly invoiced','To invoice','Invoiced']
  const rows = shared.shipments.map(s => ({...s,status:shipmentStatus(s)}))
    .filter(s => (filter === 'All' || (filter === 'Not invoiced' ? s.status !== 'Invoiced' : s.status === filter)) &&
      [s.id,s.party,s.customer,s.reference].join(' ').toLowerCase().includes(query))
    .sort((a,b) => rank.indexOf(a.status)-rank.indexOf(b.status) || (a.date < b.date ? -1 : a.date > b.date ? 1 : 0))
  const body = rows.map(s => `<tr><td>${esc(s.id)}${s.reference ? `<small>Their order ${esc(s.reference)}</small>` : ''}</td>
    <td>${esc(s.party || (s.customer ? `Customer ${s.customer} isn't in these books` : 'No customer given'))}<small>${esc(s.address || '')}</small></td>
    <td>${esc(s.date || '–')}<small>${esc([s.carrier,s.tracking].filter(Boolean).join(' · '))}</small></td>
    <td>${s.lines.map(l => `${esc(l.description)}<small>${l.sent} shipped · ${l.invoiced} invoiced</small>${
      l.warning ? `<small class="warning">${esc(l.warning)}</small>` : ''}`).join('')}</td>
    <td><span class="${s.status.replace(' ','')}">${s.status}</span>${s.cancelled ? '<small>It is still on an invoice. Void that invoice.</small>' : ''}</td>
    <td>${readOnly || s.cancelled || s.status === 'Invoiced' ? '' : `<button data-shipment="${esc(s.id)}">Create invoice</button>`}</td></tr>`).join('')
  return problems+(body ? table(['Shipment','Customer','Shipped','Items','Status',''],body)
    : `<p class="empty">${shared.shipments.length ? 'No matching shipments.' : 'Nothing has been shipped to customers yet.'}</p>`)
}
if (typeof module !== 'undefined') module.exports = {shipmentStatus,linesToInvoice,shippedWarnings,shipmentList}
