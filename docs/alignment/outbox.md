# Outbox

Version 0.2.3. How records travel between modules.

## Where

Each module writes to its own folder under the site's data root and to no other:

```text
<data root>/outbox/desk/
<data root>/outbox/purchasing/
<data root>/outbox/ledger/
<data root>/outbox/shipping/
```

A module reads the other folders and never writes, renames or deletes anything in them.

## Files

One batch per file, in JSON Lines (one JSON object per line, UTF-8, LF line endings):

```text
<module>.<record-type>.<sequence>.jsonl      for example purchasing.purchase_order.000042.jsonl
```

- `sequence` is a six-digit counter per module and record type. It starts at 000001 and has no gaps.
- A file is written under a name ending in `.partial` and renamed when complete. Readers ignore `.partial` files.
- A published file is never changed. A correction is a new record in a later batch.

## Envelope

Every line has the same outer shape:

```json
{"spec":"0.2.0","site":"prairie-test","module":"purchasing","type":"purchase_order","id":"PO-0001","rev":3,"at":"2027-01-15T16:02:11Z","by":"u-17","record":{}}
```

- `rev` rises by one each time the owner changes the record. Readers keep the highest `rev` they have seen for an ID.
- `record` holds the fields listed in `records.json`, including `status`.
- `by` is the signed-in person who made the change.

## Manifest

Each outbox folder has `manifest.json`, rewritten by its owner after every batch:

```json
{"spec":"0.2.0","site":"prairie-test","module":"purchasing","files":[{"name":"purchasing.purchase_order.000042.jsonl","bytes":1834,"sha256":"...","records":6}]}
```

A reader refuses a file that is missing from the manifest, out of sequence, or whose size or checksum differs. It imports nothing from that file and reports it (reconciliation check R11).

## Returns

- **From a customer:** an arrival of kind `customer_return` names the `shipment` it came back from. Its `purchase_order` is null, and `po_line` is the line number on that shipment. The desk lists the arrival in `returns` of the demand signal once its `fulfilled_qty` no longer counts those units.
- **To a vendor:** a shipment of kind `vendor_return` names the `arrival` the goods came in on. Its `demand_signal` is null, and each line names the `purchase_order` and `po_line`. Lines with `stock_module` `purchasing` leave Purchasing's stock.

## Same files, other uses

The outbox is also the export format, the format for moving a site between setup levels, the read-only copy in a second office suite, and the content of a Dropbox bridge folder.
