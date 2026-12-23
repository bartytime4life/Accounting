import json
import re
import tempfile
import threading
import unittest
from contextlib import closing
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from src import app


class Quiet(app.Handler):
    def log_message(self, *args):
        pass


class LocalApp(unittest.TestCase):
    """The single-user app over real HTTP."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "ledger.sqlite3"
        with closing(app.connect(path)) as db:
            app.initialize(db)
        connect = app.connect
        patch = mock.patch.object(app, "connect", lambda: connect(path))
        patch.start()
        self.addCleanup(patch.stop)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)

    def send(self, method, path, body=None):
        with closing(HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)) as link:
            link.request(method, path, None if body is None else json.dumps(body), {"Content-Type": "application/json"})
            reply = link.getresponse()
            return reply.status, reply.read()

    def test_pages_books_and_saving(self):
        for path in ("/", "/app.js", "/style.css", "/help", "/help.css", "/help.js"):
            self.assertEqual(self.send("GET", path)[0], 200)
        for script in re.findall(r'<script defer src="([^"]+)"', self.send("GET", "/")[1].decode()):
            with self.subTest(script):
                self.assertEqual(self.send("GET", script)[0], 200)
        self.assertEqual(self.send("POST", "/close", dict(through="2026-01-31")), (201, b"true"))
        status, books = self.send("GET", "/books")
        self.assertEqual((status, json.loads(books)["closed"]), (200, "2026-01-31"))


if __name__ == "__main__":
    unittest.main()
