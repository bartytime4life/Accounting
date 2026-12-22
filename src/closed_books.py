"""Closed books. Nothing dated on or before the closed date can be added or removed until they're reopened."""
from datetime import date, timedelta

if __package__:
    from .billing import iso
else:
    from billing import iso


def initialize(db):
    db.execute("CREATE TABLE IF NOT EXISTS closed_books(id INTEGER PRIMARY KEY CHECK(id=1), through TEXT NOT NULL)")


def through(db):
    row = db.execute("SELECT through FROM closed_books").fetchone()
    return row[0] if row else None


def check(db, day):
    closed = through(db)
    if closed and day <= closed:
        raise ValueError(f"The books are closed through {closed}. Use a later date, or ask an owner to reopen them.")


def save(db, obj, field):
    """Close through a date, or reopen everything with null. An earlier date reopens what came after it."""
    if not isinstance(obj, dict) or "through" not in obj:
        raise ValueError("Choose a date.")
    if obj["through"] is None:
        db.execute("DELETE FROM closed_books")
        return
    day = iso(field(obj, "through", 10))
    # A day of room, because the browser may be in a later time zone than the server.
    if day > (date.today() + timedelta(days=1)).isoformat():
        raise ValueError("Choose a date that has already passed.")
    db.execute("INSERT INTO closed_books VALUES(1,?) ON CONFLICT(id) DO UPDATE SET through=excluded.through", (day,))
