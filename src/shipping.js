// Shipments from Shipping & Receiving, shown on the Invoices page. Prices are strings of cents, or null when no price was agreed.
// What to do next about a shipment.
function shipmentStatus(s) {
  if (s.cancelled) return 'Cancelled'
  if (s.problem) return 'Check returns'
  if (s.closed) return 'Closed'
  if (s.to_credit) return 'To credit'
  const some = s.lines.some(l => l.invoiced)
  return s.to_invoice ? some ? 'Partly invoiced' : 'To invoice' : some ? 'Invoiced' : 'Returned'
}

// Units still with the customer that aren't on an invoice. Below zero, they were invoiced and came back.
const unitsLeft = l => l.sent-l.returned-l.invoiced+l.credited

function shipmentLineSummary(l) {
  return [`${l.sent} shipped`, `${l.invoiced} invoiced`, l.returned && `${l.returned} came back`,
    l.credited && `${l.credited} credited`].filter(Boolean).join(' · ')
}

// The lines a new invoice starts with: whatever left, stayed with the customer and isn't on an invoice yet.
function linesToInvoice(s) {
  return s.lines.map(l => ({...l,quantity:unitsLeft(l)})).filter(l => l.quantity > 0)
}

// The invoice to credit for returned units, with how many of each of its items. null when every unit on it was credited.
function creditForReturn(s,books) {
  const back = new Map(s.lines.map(l => [l.line,Math.max(0,-unitsLeft(l))])), found = new Map()
  for (const o of books.invoice_shipments.filter(o => o.shipment === s.id && back.get(o.line))) {
    const d = books.documents.find(d => d.id === o.document)
    if (d.void_entry) continue
    const done = books.return_credits.filter(r => r.document === d.id && r.item === o.item).reduce((n,r) => n+r.quantity,0)
    const quantity = Math.min(back.get(o.line),Number(d.items[o.item].quantity)-done)
    if (quantity > 0) found.set(d.id,[...found.get(d.id)||[],{item:o.item,quantity}])
  }
  const [first] = found
  return first ? {document:first[0],items:first[1],reason:'Returned · '+s.returns.join(', ')} : null
}

// Where an invoice line differs from its shipment. price is null until an amount is entered.
function shippedWarnings(line,quantity,price,money) {
  const notes = [], left = Math.max(0,unitsLeft(line))
  if (quantity > left) notes.push(line.returned || line.credited ? `Only ${left} left to invoice after returns and credits.` :
    `Only ${left} shipped and not invoiced yet.`)
  if (line.warning) notes.push(line.warning+' Check the agreed price before posting.')
  else if (line.price === null) notes.push('The sale has no price. Enter the one you agreed.')
  else if (price !== null && price !== BigInt(line.price)) notes.push(`The sale says ${money(BigInt(line.price))} each.`)
  return notes
}

function closeShipmentLabel(s) {
  if (s.to_credit && s.to_invoice) return 'No invoice or credit needed'
  return s.to_credit ? 'No credit needed' : 'No invoice needed'
}

function shipmentBalances(s) {
  return [s.to_invoice && `${s.to_invoice} to invoice`,s.to_credit && `${s.to_credit} to credit`].filter(Boolean).join(' · ')
}

// The list of shipments. The billing screen handles the buttons.
function shipmentList({escapeText:esc,table,shared,filter,query,readOnly}) {
  const problems = shared.problems.map(p => `<p class="warning">${esc(p)}</p>`).join('')
  const rank = ['Check returns','Cancelled','To credit','Partly invoiced','To invoice','Invoiced','Returned','Closed'], settled = ['Invoiced','Returned','Closed']
  const mixed = s => s.status === 'To credit' && s.to_invoice > 0
  const rows = shared.shipments.map(s => ({...s,status:shipmentStatus(s)}))
    .filter(s => (filter === 'All' || (filter === 'Open' ? !settled.includes(s.status) : s.status === filter) ||
      (filter === 'Partly invoiced' && mixed(s))) &&
      [s.id,s.party,s.customer,s.reference].join(' ').toLowerCase().includes(query))
    .sort((a,b) => rank.indexOf(a.status)-rank.indexOf(b.status) || (a.date < b.date ? -1 : a.date > b.date ? 1 : 0))
  const body = rows.map(s => `<tr><td>${esc(s.id)}${s.reference ? `<small>Their order ${esc(s.reference)}</small>` : ''}</td>
    <td data-label="Customer">${esc(s.party || (s.customer ? `Customer ${s.customer} isn't in these books` : 'No customer given'))}<small>${esc(s.address || '')}</small>${s.problem ? `<small class="warning">${esc(s.problem)}</small>` : ''}</td>
    <td data-label="Shipped">${esc(s.date || '–')}<small>${esc([s.carrier,s.tracking].filter(Boolean).join(' · '))}</small></td>
    <td data-label="Items">${s.lines.map(l => `${esc(l.description)}<small>${esc(shipmentLineSummary(l))}</small>${
      l.warning ? `<small class="warning">${esc(l.warning)}</small>` : ''}`).join('')}</td>
    <td><span class="${s.status.replace(' ','')}">${s.status}</span>${mixed(s) ? `<small>${shipmentBalances(s)}</small>` : ''}
      ${s.cancelled ? '<small>It is still on an invoice. Void that invoice.</small>' : ''}${s.late ? `<small>Shipped ${s.late} days ago</small>` : ''}${s.closed ? `<small>${esc(s.closed)}</small>` : ''}</td>
    <td>${readOnly || shared.blocked || s.problem || s.cancelled || settled.includes(s.status) ? '' : `<div class="shipmentActions">
      ${s.to_credit ? `<button data-returned="${esc(s.id)}">Credit return</button>` : ''}
      ${s.to_invoice ? `<button data-shipment="${esc(s.id)}">Create invoice</button>` : ''}
      <button class="link" data-close-shipment="${esc(s.id)}">${closeShipmentLabel(s)}</button></div>`}</td></tr>`).join('')
  return problems+(body ? `<div class="shipmentList">${table(['Shipment','Customer','Shipped','Items','Status','Actions'],body)}</div>`
    : `<p class="empty">${shared.shipments.length ? 'No matching shipments.' : 'Nothing has been shipped to customers yet.'}</p>`)
}
if (typeof module !== 'undefined') module.exports = {shipmentStatus,shipmentLineSummary,linesToInvoice,creditForReturn,shippedWarnings,shipmentList}
