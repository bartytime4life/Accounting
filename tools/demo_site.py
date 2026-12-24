"""Made-up files from the other apps, so the demo can show orders and shipments.

Each app shares its records the way docs/alignment/outbox.md describes. fill() writes those files into a folder and then
uses Ledger as its owner and bookkeeper would, through the same requests the browser makes.
"""
import hashlib
import io
import json
from datetime import date, timedelta

SITE = "fernhill-joinery"
TODAY = date.today()


def day(ago):
    return (TODAY - timedelta(days=ago)).isoformat()


def record(module, kind, key, status, /, **fields):
    at = day(1) + "T15:00:00Z"
    return dict(spec="0.2.3", site=SITE, module=module, type=kind, id=key, rev=1, at=at, by="u-1",
                record=dict(fields, id=key, status=status, updated_at=at, updated_by="u-1"))


def publish(root, module, **kinds):
    """Write one batch of each kind of record, and the manifest that lists them."""
    folder, files = root / module, []
    folder.mkdir(parents=True, exist_ok=True)
    for kind, records in kinds.items():
        if not records:
            continue
        name = f"{module}.{kind}.000001.jsonl"
        content = "".join(json.dumps(r) + "\n" for r in records).encode()
        (folder / name).write_bytes(content)
        files.append(dict(name=name, bytes=len(content), sha256=hashlib.sha256(content).hexdigest(), records=len(records)))
    (folder / "manifest.json").write_text(json.dumps(dict(spec="0.2.3", site=SITE, module=module, files=files)), encoding="utf-8")


def order(key, vendor, status, due, *lines):
    return record("purchasing", "purchase_order", key, status, vendor=vendor, requisition=None, author="u-1", approvers=["u-2"], due_date=due,
                  lines=[dict(line=n, item=item, description=what, qty=qty, received_qty=got, price=price, currency="USD", unit=unit, mr=None)
                         for n, (item, what, qty, got, price, unit) in enumerate(lines, 1)])


def purchasing(root):
    publish(root, "purchasing",
            vendor=[record("purchasing", "vendor", key, "active", name=name, terms_days=days) for key, name, days in (
                ("VEN-0001", "Tall Timber Supply", 30), ("VEN-0002", "Keystone Hardware", 30), ("VEN-0003", "Brightline Finishes", 15))],
            purchase_order=[
                order("PO-1038", "VEN-0001", "received", day(12), ("OAK-1X8", "White oak, 1 x 8 in, planed", 160, 160, 1125, "ft"),
                      ("PLY-BIR", "Birch plywood, 3/4 in", 24, 24, 8850, "sheet")),
                order("PO-1041", "VEN-0001", "received", day(3), ("WAL-1X6", "Black walnut, 1 x 6 in, planed", 120, 120, 1480, "ft"),
                      ("PLY-WAL", "Walnut plywood, 3/4 in", 10, 10, 16400, "sheet")),
                order("PO-1042", "VEN-0002", "partially_received", day(-2), ("RUN-22", "Soft-close drawer runners, 22 in", 60, 40, 2150, "pair"),
                      ("HNG-110", "Concealed hinges, 110 degrees", 200, 200, 385, "each")),
                order("PO-1043", "VEN-0003", "in_transit", day(-5), ("OIL-MAT", "Hard wax oil, matte", 12, 0, 6400, "can"),
                      ("ABR-240", "Abrasive discs, 240 grit", 10, 0, 2875, "box")),
                order("PO-1044", "VEN-0001", "issued", day(-16), ("OAK-1X8", "White oak, 1 x 8 in, planed", 240, 0, 1125, "ft"))])


def sales_and_shipments(root, returns=()):
    items = {"DESK-RC": ("Reception desk, white oak", 486000), "BNCH-6": ("Upholstered bench, 6 ft", 142500), "TBL-CAF": ("Cafe table, walnut top", 58500),
             "SHLF-DP": ("Display shelving bay", 117500), "CAB-WL": ("Wall cabinet, shaker", 64000)}
    sales = (("DS-0207", "CUS-0004", "BNCH-6", 6, "PO 88120"), ("DS-0208", "CUS-0001", "TBL-CAF", 8, "HSC-311"), ("DS-0209", "CUS-0006", "SHLF-DP", 4, "BB 2207"),
             ("DS-0210", "CUS-0003", "DESK-RC", 1, "MDG-0914"), ("DS-0211", "CUS-0003", "CAB-WL", 5, "MDG-0914"))
    publish(root, "desk", demand_signal=[
        record("desk", "demand_signal", key, "confirmed", kind="sale", item=item, qty=qty, due_date=day(-20), price=items[item][1], currency="USD",
               order_reference=reference, customer=customer) for key, customer, item, qty, reference in sales])

    def shipment(key, customer, address, ago, carrier, tracking, *lines):
        found = {sale: (item, items[item][0]) for sale, _, item, _, _ in sales}
        return record("shipping", "shipment", key, "delivered" if ago > 3 else "shipped", kind="sale", customer=customer, vendor=None, ship_to=address,
                      shipped_date=day(ago), carrier=carrier, tracking=tracking,
                      lines=[dict(line=n, demand_signal=sale, item=found[sale][0], description=found[sale][1], qty=qty, stock_module="desk")
                             for n, (sale, qty) in enumerate(lines, 1)])

    publish(root, "shipping",
            shipment=[shipment("SH-0118", "CUS-0004", "162 Front Street, Riverton", 13, "Riverton Freight", "RF 40218", ("DS-0207", 6)),
                      shipment("SH-0119", "CUS-0001", "120 Front Street, Riverton", 9, "Own van", None, ("DS-0208", 8)),
                      shipment("SH-0120", "CUS-0006", "190 Front Street, Riverton", 4, "Riverton Freight", "RF 40377", ("DS-0209", 4)),
                      shipment("SH-0121", "CUS-0003", "148 Front Street, Riverton", 1, "Own van", None, ("DS-0210", 1), ("DS-0211", 5))],
            arrival=returns)


def damaged_table():
    return record("shipping", "arrival", "AV-0033", "recorded", kind="customer_return", purchase_order=None, shipment="SH-0119", arrived_date=day(5),
                  carrier=None, tracking=None, lines=[dict(line=1, po_line=1, demand_signal="DS-0208", item="TBL-CAF",
                                                           description="Cafe table, walnut top", qty=1, damaged_qty=1, lot=None, serials=[])])


class Browser:
    """Sends requests straight to Ledger, signed in as one person."""

    def __init__(self, site, token):
        self.site, self.cookie = site, f"{site.cookie}={token}"

    def post(self, path, **data):
        body, seen = json.dumps(data).encode(), []
        env = {"REQUEST_METHOD": "POST", "PATH_INFO": path, "HTTP_HOST": self.site.host, "HTTP_ORIGIN": self.site.origin, "HTTP_COOKIE": self.cookie,
               "CONTENT_TYPE": "application/json", "CONTENT_LENGTH": str(len(body)), "REMOTE_ADDR": "127.0.0.1",
               "wsgi.input": io.BytesIO(body), "wsgi.errors": io.StringIO()}
        reply = b"".join(self.site(env, lambda status, headers: seen.append(int(status[:3]))))
        if seen[0] >= 300:
            raise SystemExit(f"{path} {data}: {reply.decode()}")
        return json.loads(reply)


def fill(root, owner, bookkeeper, company):
    """Share the files, connect both apps, then enter one bill from an order and two invoices from shipments."""
    purchasing(root)
    sales_and_shipments(root)
    base = f"/c/{company}"
    owner.post(f"{base}/purchasing/connect", on=True)
    owner.post(f"{base}/shipping/connect", on=True)
    bookkeeper.post(f"{base}/documents", kind="bill", number="TT-88214", party="Tall Timber Supply", date=day(10), due=day(-20), order="PO-1038", request_id="site-1",
                    items=[dict(line=1, description="White oak, 1 x 8 in, planed", code="5000", quantity="160", price="11.25"),
                           dict(line=2, description="Birch plywood, 3/4 in", code="5000", quantity="24", price="88.50"),
                           dict(description="Delivery", code="5000", quantity="1", price="85.00")])
    for number, (shipment, party, terms, ago, what, quantity, price) in enumerate((
            ("SH-0118", "The Quarry Hotel", 45, 12, "Upholstered bench, 6 ft", "6", "1425.00"),
            ("SH-0119", "Harbor Street Cafe", 30, 8, "Cafe table, walnut top", "8", "585.00")), 2):
        bookkeeper.post(f"{base}/documents", kind="invoice", number=f"INV-S{shipment[3:]}", party=party, date=day(ago), due=day(ago - terms), shipment=shipment,
                        request_id=f"site-{number}", tax_rate=1, items=[dict(line=1, description=what, code="4000", quantity=quantity, price=price, taxable=True)])
    # One table comes back after it was invoiced, so it waits for a credit.
    sales_and_shipments(root, [damaged_table()])
