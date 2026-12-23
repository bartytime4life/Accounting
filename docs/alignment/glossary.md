# Glossary

Version 0.2.3. These words mean one thing in every module, on screens and in data.

| Term | Meaning | Replaces |
| --- | --- | --- |
| Site | One business using the modules: one purchasing workspace, one Ledger company, one desk, one shipping app | |
| Data root | The one folder that holds every module's data for a site | |
| Demand signal | A reason to make or supply something: a customer order, a sale, a forecast quantity | "Demand" in the desk schema |
| Customer order | A confirmed order from a customer | "Orders" in desk plans |
| Material requirement | The quantity of one purchased item needed by a date, after stock and open purchase orders | "Demand" rows and buyer actions in purchasing |
| Item | Anything stocked, bought or made, identified by an item ID | SKU, material, part, component |
| Base unit | The one unit an item is counted in. Every quantity of that item uses it | |
| Vendor | A party the site buys from | Supplier |
| Requisition | An internal request to buy | Request |
| Purchase order | An approved commitment to a vendor. "Order" alone is not used | Order |
| Receipt | Goods received against a purchase order. Nothing else is called a receipt | |
| Arrival | Goods that reached the dock, before Purchasing posts them as a receipt | |
| Shipment | Goods that left the dock for a customer or back to a vendor | |
| Customer | A party the site sells to, numbered by Ledger | |
| Customer acceptance | A customer accepting delivered work | "Receipt" in the desk schema |
| Vendor invoice | A vendor's request for payment | "Bill" in Ledger, "invoice" in purchasing |
| Customer invoice | The site's request for payment from a customer | "Invoice" in Ledger |
| Customer payment | Money received from a customer | "Receive" in Ledger |
| Three-way match | Agreement of purchase order, receipt and vendor invoice, line by line, on quantity and price | |
| Payment | Money sent to a vendor against a vendor invoice | |
| Ledger posting | A balanced journal entry in the general ledger | |
| Stock movement list | The list of stock movements in purchasing | "Ledger" in purchasing |
| Outbox | A module's folder of append-only files that publish its records to the others | |
| Change record | One uneditable entry saying who changed what, when, and from what source | Audit event, change history |
