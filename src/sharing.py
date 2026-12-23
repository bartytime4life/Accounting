"""Gives customers permanent numbers and shares them with the other apps. publishing.py writes the files."""


def assign(books, last):
    """Give each customer without a number the one it had before a restore, or the next one. A number never moves to someone else."""
    taken = {r[0] for r in books.execute("SELECT customer FROM contacts WHERE customer IS NOT NULL")}
    before = {record["name"].casefold(): key for key, (_, record) in last.items() if key not in taken}
    highest = max((int(key[4:]) for key in taken | set(last)), default=0)
    with books:
        for r in list(books.execute("SELECT id,name FROM contacts WHERE kind='customer' AND customer IS NULL ORDER BY id")):
            number = before.pop(r["name"].casefold(), None)
            if not number:
                highest += 1
                number = f"CUS-{highest:04d}"
            books.execute("UPDATE contacts SET customer=? WHERE id=?", (number, r["id"]))


def customers(books, last):
    """Every customer in the shared format, by number. last is what was shared before."""
    assign(books, last)
    found = {r["customer"]: dict(status="active" if r["active"] else "inactive", name=r["name"], address=r["address"], terms_days=r["terms"])
             for r in books.execute("SELECT * FROM contacts WHERE customer IS NOT NULL ORDER BY id")}
    # Books restored from before a customer existed no longer hold it.
    return found | {key: dict(record, status="inactive") for key, (_, record) in last.items() if key not in found}
