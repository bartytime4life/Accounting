"""Open Ledger on the books of a made-up company, to try it or to show it to someone.

    python tools/demo.py

On Windows, Demo.cmd does the same. The demo is the online edition with two years of invented work by Fernhill Joinery, a
furniture maker, and made-up orders and shipments from the other apps. It signs you in as the owner.

Everything is in a temporary folder that is deleted when you stop it, so change anything you like. Your own books are never opened.
Closing the window leaves the folder behind, and the next demo deletes it.
"""
import argparse
import logging
import shutil
import sys
import tempfile
import time
import webbrowser
from contextlib import closing
from pathlib import Path
from threading import Thread

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]

import demo_books  # noqa: E402
import demo_site  # noqa: E402
from src import online, outbox, tenancy  # noqa: E402

COMPANY, EMPTY = "Fernhill Joinery", "Brand New Company"
PASSWORD = "correct horse battery"
PEOPLE = (("owner@example.com", "Robin Hale", "owner"), ("books@example.com", "Sam Ortiz", "bookkeeper"), ("cpa@example.com", "Lee Marsh", "accountant"))


class Demo:
    """Ledger's own online edition, with one extra address that signs you in."""

    def __init__(self, folder, port):
        shared = outbox.Outbox(folder / "outbox" / "purchasing", demo_site.SITE)
        self.store = tenancy.Store(folder / "ledger")
        self.site = online.Online(self.store, f"http://127.0.0.1:{port}", shared=shared)
        # Browsers share cookies between ports, so a different name keeps the real Ledger signed in.
        self.site.cookie = "ledger-demo"
        self.fill(folder / "outbox")

    def fill(self, files):
        store, users = self.store, {}
        for email, name, role in PEOPLE:
            users[role] = dict(id=store.register(email, name, PASSWORD), name=name, email=email)
        owner = users["owner"]
        self.company = store.create_company(owner, COMPANY, "sole", "both")
        with closing(store.books(self.company, owner, "/opening")) as db:
            demo_books.fill(db)
        for role in ("bookkeeper", "accountant"):
            store.accept(users[role], store.invite(self.company, owner, role, users[role]["name"]))
        demo_site.fill(files, *(demo_site.Browser(self.site, store.start_session(users[role]["id"])) for role in ("owner", "bookkeeper")), self.company)
        store.back_up(self.company)
        # Last, because an owner can connect the other apps only while there is one company.
        self.empty = store.create_company(owner, EMPTY, "sole", "services")
        self.owner = owner["id"]

    def __call__(self, env, start):
        if env["PATH_INFO"] == "/demo":
            start("303 See Other", [("Location", f"/c/{self.company}/"), ("Content-Length", "0"), *self.site.set_cookie(self.store.start_session(self.owner))])
            return [b""]
        return self.site(env, start)


def clear(port):
    """Delete what a demo left behind when its window was closed. One that is still starting is newer than ten minutes."""
    for left in Path(tempfile.gettempdir()).glob(f"ledger-demo-{port}-*"):
        if time.time() - left.stat().st_mtime > 600:
            shutil.rmtree(left, ignore_errors=True)


def main():
    ask = argparse.ArgumentParser(description="Open Ledger on the books of a made-up company.")
    ask.add_argument("--port", type=int, default=8770)
    ask.add_argument("--no-browser", action="store_true", help="only print the address")
    choice = ask.parse_args()
    from waitress import create_server
    logging.basicConfig()
    if online.running(choice.port):
        address = f"http://127.0.0.1:{choice.port}/demo"
        print(f"The demo is already open at {address}")
        return choice.no_browser or webbrowser.open(address)
    clear(choice.port)
    print("Making two years of books for a made-up company. This takes a few seconds.", flush=True)
    with tempfile.TemporaryDirectory(prefix=f"ledger-demo-{choice.port}-", ignore_cleanup_errors=True) as folder:
        demo = Demo(Path(folder), choice.port)
        server = create_server(demo, host="127.0.0.1", port=choice.port, threads=8, ident="")
        address = f"http://127.0.0.1:{choice.port}/demo"
        print(f"\nOpen {address}\nPress Ctrl+C in this window to stop the demo and delete everything in it.", flush=True)
        if not choice.no_browser:
            Thread(target=webbrowser.open, args=(address,), daemon=True).start()
        try:
            server.run()
        except KeyboardInterrupt:
            pass
        finally:
            server.close()


if __name__ == "__main__":
    main()
