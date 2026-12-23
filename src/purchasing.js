// Orders from Purchasing Manager, shown on the Bills page. Prices are strings of cents.
// How much of an order was ordered, received and billed, in money, and what to do next.
function orderSums(o) {
  const sum = of => o.lines.reduce((n,l) => n+BigInt(l.price)*BigInt(of(l)),0n)
  const waiting = o.lines.some(l => l.received > l.billed)
  const status = waiting ? 'To bill' : o.lines.every(l => l.billed >= l.limit) ? 'Billed'
    : o.lines.some(l => l.billed > l.received) ? 'Billed early' : 'Awaiting delivery'
  return {ordered:sum(l => l.limit),received:sum(l => l.received),billed:sum(l => l.billed),status}
}

// The lines a new bill starts with: what arrived and isn't billed yet, or else everything not billed yet.
function linesToBill(o) {
  const arrived = o.lines.some(l => l.received > l.billed)
  return o.lines.map(l => ({...l,quantity:(arrived ? l.received : l.limit)-l.billed})).filter(l => l.quantity > 0 && BigInt(l.price))
}

// Where a bill line differs from its order. price is null until an amount is entered.
function lineWarnings(line,quantity,price,money) {
  const notes = [], waiting = Math.max(0,line.received-line.billed)
  if (quantity > waiting) notes.push(`${waiting ? `Only ${waiting} received and not billed yet.` : 'Nothing received is waiting to be billed.'} Check before you pay.`)
  if (price !== null && price !== BigInt(line.price)) notes.push(`The order says ${money(BigInt(line.price))} each.`)
  return notes
}

// What a bill is still waiting for, in words. waiting is null when Ledger could not ask.
function deliveryNote(waiting) {
  if (!waiting) return "Ledger can't check whether everything on this bill arrived."
  return waiting.map(w => w.short === null ? `Order ${w.order} can't be read, so check whether “${w.description}” arrived.`
    : `${w.short} of ${w.quantity} “${w.description}” ${w.ended ? 'never arrived, and the order has ended' : w.short === 1 ? "hasn't arrived" : "haven't arrived"}.`).join(' ')
}

// The list of orders. The billing screen handles the buttons.
function orderList({escapeText:esc,money,table,shared,filter,query,readOnly}) {
  const problems = shared.problems.map(p => `<p class="warning">${esc(p)}</p>`).join('')
  const rank = ['To bill','Billed early','Awaiting delivery','Billed']
  const rows = shared.orders.map(o => ({...o,...orderSums(o)}))
    .filter(o => (filter === 'All' || (filter === 'Not billed' ? o.status !== 'Billed' : o.status === filter)) && (o.id+' '+o.party).toLowerCase().includes(query))
    .sort((a,b) => rank.indexOf(a.status)-rank.indexOf(b.status) || (a.due < b.due ? -1 : a.due > b.due ? 1 : 0))
  const body = rows.map(o => `<tr><td>${esc(o.id)}</td><td>${esc(o.party)}<small>${esc(o.lines[0].description)}${o.lines.length > 1 ? ` and ${o.lines.length-1} more` : ''}</small></td>
    <td data-label="Delivery due">${esc(o.due ? dayLabel(o.due) : '–')}</td><td class="tag"><span class="${o.status.replace(' ','')}">${o.status}</span></td><td class="main">${money(o.ordered)}</td><td data-label="Received">${money(o.received)}</td><td data-label="Billed">${money(o.billed)}</td>
    <td>${readOnly || o.status === 'Billed' ? '' : `<button data-order="${esc(o.id)}">Enter bill</button>`}</td></tr>`).join('')
  return problems+(body ? table(['Order','Vendor','Delivery due','Status','Ordered','Received','Billed',''],body,'cards')
    : `<p class="empty">${shared.orders.length ? 'No matching orders.' : 'No orders have been sent to vendors yet.'}</p>`)
}
if (typeof module !== 'undefined') module.exports = {orderSums,linesToBill,lineWarnings,deliveryNote,orderList}
