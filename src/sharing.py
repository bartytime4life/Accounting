"""Publishes customers for the other apps, as described in docs/alignment/outbox.md.

What was published is remembered in the directory, not in the books. Restoring a company's books therefore publishes the
restored details as a new version, and never gives a number that was used before to someone else."""
import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

SPEC = "0.2.2"  # Installed servers ship only src, so a test keeps this equal to docs/alignment.


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS shared_customers(
            id TEXT PRIMARY KEY, rev INTEGER NOT NULL, record TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS shared_files(
            number INTEGER PRIMARY KEY, site TEXT NOT NULL, body TEXT NOT NULL);
    """)


def known(db):
    return {r["id"]: (r["rev"], json.loads(r["record"])) for r in db.execute("SELECT * FROM shared_customers")}


def assign(books, shared):
    """Give each customer without a number the one it had before a restore, or the next one."""
    taken = {r[0] for r in books.execute("SELECT customer FROM contacts WHERE customer IS NOT NULL")}
    before = {record["name"].casefold(): key for key, (_, record) in shared.items() if key not in taken}
    last = max((int(key[4:]) for key in taken | set(shared)), default=0)
    with books:
        for r in list(books.execute("SELECT id,name FROM contacts WHERE kind='customer' AND customer IS NULL ORDER BY id")):
            number = before.pop(r["name"].casefold(), None)
            if not number:
                last += 1
                number = f"CUS-{last:04d}"
            books.execute("UPDATE contacts SET customer=? WHERE id=?", (number, r["id"]))


def customers(db):
    return [dict(id=r["customer"], status="active" if r["active"] else "inactive", name=r["name"], address=r["address"],
                 terms_days=r["terms"]) for r in db.execute("SELECT * FROM contacts WHERE customer IS NOT NULL ORDER BY id")]


def stage(db, site, records, by):
    """Save a new version of every customer that changed. Runs inside the caller's transaction."""
    other = db.execute("SELECT site FROM shared_files WHERE site!=? LIMIT 1", (site,)).fetchone()
    if other:
        raise ValueError(f"Customers were already shared for the site {other['site']}, and site.json now says {site}.")
    at, shared, lines = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), known(db), []
    # Books restored from before a customer existed no longer hold it.
    gone = [dict(old, status="inactive") for key, (_, old) in shared.items() if key not in {r["id"] for r in records}]
    for record in records + gone:
        rev, old = shared.get(record["id"], (0, None))
        if record == old:
            continue
        db.execute("INSERT OR REPLACE INTO shared_customers VALUES(?,?,?)", (record["id"], rev + 1, json.dumps(record)))
        lines.append(json.dumps(dict(spec=SPEC, site=site, module="ledger", type="customer", id=record["id"], rev=rev + 1, at=at, by=by,
                                     record=dict(record, updated_at=at, updated_by=by)), ensure_ascii=False) + "\n")
    if lines:
        db.execute("INSERT INTO shared_files(site,body) VALUES(?,?)", (site, "".join(lines)))


def place(path, content):
    """Readers ignore .partial files, so they never see half a file."""
    partial = path.with_name(path.name + ".partial")
    with open(partial, "wb") as file:
        file.write(content)
        file.flush()
        os.fsync(file.fileno())
    os.replace(partial, path)


def write(db, folder, site):
    """Write every file that is missing, then the list of files. Never changes one that is there."""
    files = {f"ledger.customer.{r['number']:06d}.jsonl": r["body"].encode() for r in db.execute("SELECT * FROM shared_files ORDER BY number")}
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for path in folder.iterdir():
        if re.fullmatch(r"ledger\..+\.jsonl", path.name) and (path.name not in files or path.stat().st_size != len(files[path.name])):
            raise ValueError(f"{path.name} in the shared folder was not written by this Ledger, or was changed. Nothing was overwritten.")
    for name, content in files.items():
        if not (folder / name).exists():
            place(folder / name, content)
    listed = json.dumps(dict(spec=SPEC, site=site, module="ledger", files=[
        dict(name=name, bytes=len(content), sha256=hashlib.sha256(content).hexdigest(), records=content.count(b"\n"))
        for name, content in files.items()])).encode() + b"\n"
    manifest = folder / "manifest.json"
    if not manifest.exists() or manifest.read_bytes() != listed:
        place(manifest, listed)


def publish(store, company, user, folder, site):
    """Bring the shared files up to date. Returns what went wrong, or None. A problem never blocks bookkeeping."""
    try:
        with store.lock(company), closing(store.books(company, user, "/shipping/numbers")) as books, closing(store.directory()) as db:
            assign(books, known(db))
            records = customers(books)
        with store.change() as db:
            stage(db, site, records, f"u-{user['id']}")
            write(db, folder, site)
    except (OSError, ValueError, sqlite3.Error) as error:
        return str(error) if isinstance(error, ValueError) else f"The shared folder could not be written: {error}"
    return None
