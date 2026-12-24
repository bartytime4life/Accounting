# Orders and shipments from the other apps

Ledger works on its own. If your business also uses Purchasing Manager or Shipping & Receiving, Ledger can enter bills from orders and invoices from shipments, so nobody types them twice.

This needs the online edition, with the apps on one computer and a folder they share. Whoever set up your computer connects the folder first. Then an owner turns each one on under **Settings**.

## Bills from orders

![Four purchase orders. Two have arrived and are ready to bill, and two are awaiting delivery](../images/app/orders.webp)

Under **Settings → Purchasing Manager**, choose **Read orders**. Then **Bills → Orders** lists every order sent to a vendor, with what was ordered, received and billed.

| Status | Meaning |
| --- | --- |
| **To bill** | Something arrived that isn't on a bill yet |
| **Awaiting delivery** | Nothing has arrived that needs a bill |
| **Billed early** | The bill came before the goods |
| **Billed** | Everything is on a bill |

1. Choose **Enter bill**. The form starts with what arrived.
2. Check it against the vendor's bill. Add delivery or other charges, and choose the accounts. Ledger notes when a quantity or price differs from the order.
3. Post it.

Ledger refuses to bill more than was ordered. If you pay a bill before its goods arrive, such as a deposit, tick **Pay before delivery**.

## Invoices from shipments

![Three shipments. Two are ready to invoice, and one has a return to credit](../images/app/shipments.webp)

Under **Settings → Shipping & Receiving**, choose **Share customers and read shipments**. Then **Invoices → Shipments** lists what left, and how much of it is on an invoice.

| Status | Meaning |
| --- | --- |
| **To invoice** | Nothing on it is invoiced yet |
| **Partly invoiced** | Some of it is |
| **Invoiced** | All of it is |
| **To credit** | The customer sent something back after you invoiced it |
| **Returned** | Everything came back before it was invoiced |
| **Closed** | Someone decided it needs no invoice or credit |
| **Check returns** | A return doesn't fit the shipment. Correct it in Shipping & Receiving |
| **Cancelled** | The shipment was cancelled after it was invoiced. Void the invoice |

1. Choose **Create invoice**. The form starts with what isn't invoiced yet, at the prices agreed in the sale.
2. Check each price, choose the account and sales tax, and post it.

When something comes back, choose **Credit return**. Ledger fills in what was returned at the original price. For samples and free replacements, choose **No invoice needed** and give a reason.

A shipment with no invoice after five days shows how long ago it left.

## What the other apps can see

- Purchasing Manager sees which orders are billed and paid.
- The shared folder holds the name, address, payment terms and status of every customer, and budgets you chose to share. Anyone who can open the folder can read them.
- Emails, phone numbers and customer balances are never shared.

**Stop sharing** or **Stop reading orders** ends new updates. What was already shared stays in the folder.
