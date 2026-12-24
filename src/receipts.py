"""Files attached to bills and invoices, such as receipts.

The books list each file, and the file itself is beside them, named by its contents. Files are never changed or
deleted, so every backup of the books can share one copy of each.
"""
import base64
import binascii
import hashlib
import os
import re
import shutil
import tempfile
import time
from pathlib import Path
from urllib.parse import quote
from zipfile import ZipInfo

MOST, EACH, TOTAL = 3 * 1024 * 1024, 20, 2 * 1024**3
# How each kind of file starts. The type sent to a browser comes from here, never from the person who attached it.
KINDS = ((b"%PDF-", "application/pdf"), (b"\xff\xd8\xff", "image/jpeg"), (b"\x89PNG\r\n\x1a\n", "image/png"))


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS receipts(
        id INTEGER PRIMARY KEY AUTOINCREMENT, document INTEGER NOT NULL REFERENCES documents(id), name TEXT NOT NULL,
        mime TEXT NOT NULL, size INTEGER NOT NULL, hash TEXT NOT NULL, UNIQUE(document,hash))""")


def folder(books):
    return Path(books).with_suffix(".files")


def folder_of(db):
    path = db.execute("PRAGMA database_list").fetchone()["file"]
    if not path:
        raise ValueError("These books have nowhere to keep files.")
    return folder(path)


def rows(db):
    return [dict(r) for r in db.execute("SELECT id,document,name,size FROM receipts ORDER BY id")]


def write(place, name, content):
    """Write beside the target and rename, so an interrupted write never looks complete."""
    place.mkdir(mode=0o700, exist_ok=True)
    handle, partial = tempfile.mkstemp(suffix=".partial", dir=place)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.replace(partial, place / name)
    finally:
        Path(partial).unlink(missing_ok=True)


class Damaged(ValueError):
    """An attached file that is missing, or is no longer what was attached."""

    def __init__(self, path):
        super().__init__(f"{path.name} failed verification.")
        self.path = path


def verified_file(path, digest, size):
    try:
        if path.stat().st_size == size:
            content = path.read_bytes()
            if hashlib.sha256(content).hexdigest() == digest:
                return content
    except OSError as error:
        raise Damaged(path) from error
    raise Damaged(path)


def copy_missing(source, target, references):
    """Only put verified content into the shared store, so a failed copy can be retried."""
    for digest, size in references:
        if not (target / digest).exists():
            write(target, digest, verified_file(source / digest, digest, size))


def intact(path, digest, size):
    try:
        return bool(verified_file(path, digest, size))
    except Damaged:
        return False


def copy_snapshot(db, source, target, *, repair_live=False):
    """Copy the files these books list. Returns each one that has no good copy at the target, and which copies are bad."""
    # Scheduled backups can precede the first opening of a pre-attachment book.
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='receipts'").fetchone():
        return []
    references = db.execute("SELECT hash, size FROM receipts GROUP BY hash, size ORDER BY min(id)").fetchall()
    for digest, size in references:
        if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("Invalid receipt name.")
    lost = []
    for digest, size in references:
        try:
            copy_missing(source, target, [(digest, size)])
            verified_file(target / digest, digest, size)
            continue
        except Damaged:
            good, there = intact(source / digest, digest, size), (target / digest).exists()
        # Only a restore may replace an existing file. Never overwrite a shared backup.
        if good and repair_live:
            write(target, digest, verified_file(source / digest, digest, size))
            verified_file(target / digest, digest, size)
        elif good and not there:
            raise ValueError("An attached file could not be copied, so the books could not be backed up.")
        else:
            lost += [dict(hash=digest, name=name, kind=kind, number=number, source=not good, target=there)
                     for name, kind, number in db.execute("""SELECT r.name, d.kind, d.number FROM receipts r
                     JOIN documents d ON d.id=r.document WHERE r.hash=? AND r.size=? ORDER BY r.id""", (digest, size))]
    return lost


def explain(file, company):
    """Name a file that is not in the backups, and say what to do about it."""
    text = f"{file['name']}, attached to {file['kind']} {file['number']}, "
    place = f"{company}/files/{file['hash']}"
    if file["source"]:
        return (text + f"is missing or damaged. Remove the file from the {file['kind']} and attach it again." +
                (f" Whoever runs Ledger should also delete the damaged copy, {place} in the backup folder." if file["target"] else ""))
    return text + f"is fine here, but its copy in the backup folder is damaged. Whoever runs Ledger can delete {place} there, and Ledger saves a good copy."


def save(db, obj, field):
    if isinstance(obj, dict) and "remove" in obj:
        key = obj["remove"]
        if type(key) is not int or not 0 < key < 2**63 or not db.execute("DELETE FROM receipts WHERE id=?", (key,)).rowcount:
            raise ValueError("That file was already removed.")
        return
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f\x7f]', "-", field(obj, "name", 120))
    document = obj.get("document")
    if type(document) is not int or not 0 < document < 2**63 or not db.execute("SELECT 1 FROM documents WHERE id=?", (document,)).fetchone():
        raise ValueError("Unknown invoice or bill.")
    try:
        content = base64.b64decode(obj.get("data"), validate=True)
    except (TypeError, ValueError, binascii.Error):
        raise ValueError("That file could not be read.") from None
    if len(content) > MOST:
        raise ValueError("Attach a file up to 3 MB.")
    mime = next((mime for start, mime in KINDS if content.startswith(start)), None)
    if not mime:
        raise ValueError("Attach a PDF, JPEG or PNG file.")
    if db.execute("SELECT count(*) FROM receipts WHERE document=?", (document,)).fetchone()[0] >= EACH:
        raise ValueError(f"An invoice or bill can have up to {EACH} files.")
    if db.execute("SELECT coalesce(sum(size),0) FROM receipts").fetchone()[0] + len(content) > TOTAL:
        raise ValueError("This company's files have reached the 2 GB limit.")
    digest = hashlib.sha256(content).hexdigest()
    if db.execute("SELECT 1 FROM receipts WHERE document=? AND hash=?", (document, digest)).fetchone():
        raise ValueError(f"{name} is already attached.")
    place = folder_of(db)
    try:
        verified_file(place / digest, digest, len(content))
    except Damaged:  # It is new, or it was damaged and this repairs it.
        write(place, digest, content)
    db.execute("INSERT INTO receipts(document,name,mime,size,hash) VALUES(?,?,?,?,?)", (document, name, mime, len(content), digest))


def read(db, key):
    """A file's contents, its type and the header that names it. None when there is no such file."""
    row = db.execute("SELECT * FROM receipts WHERE id=?", (int(key),)).fetchone() if re.fullmatch("[1-9][0-9]{0,17}", key) else None
    if not row:
        return None
    try:
        content = (folder_of(db) / row["hash"]).read_bytes()
    except OSError:
        return None
    return content, row["mime"], "inline; filename*=UTF-8''" + quote(row["name"], safe="")


def pack(db, archive):
    """Add every file to an export. Returns how many there are and how many could not be found."""
    count = lost = 0
    for row in db.execute("SELECT id,name,hash FROM receipts ORDER BY id"):
        path = folder_of(db) / row["hash"]
        if path.is_file():
            item = ZipInfo(f"receipts/{row['id']}-{row['name']}", time.localtime()[:6])
            with path.open("rb") as source, archive.open(item, "w") as target:
                shutil.copyfileobj(source, target)
            count += 1
        else:
            lost += 1
    return count, lost
