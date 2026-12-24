"""Restart control and draft client loading for both Accounting servers."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import uuid


def revision():
    try:
        root = Path(os.environ['LOCALAPPDATA']) / 'Programs/Business Suite/Updates'
        if (root / 'pending.json').exists():
            return None
        app = json.loads((root / 'installed.json').read_bytes())['apps']['Accounting']
        if Path(app['root']).resolve() == Path(__file__).resolve().parents[1] and re.fullmatch('[a-f0-9]{40}', app['version']):
            return app['version']
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


class Guard:
    def __init__(self):
        self.initial = revision()
        self.lock = threading.RLock()
        self.pages = {}
        self.pending = self.restarting = False
        self.last_check = 0
        self.enabled = bool(self.initial or (Path.home() / 'Central Storage Backups/draft-sync.json').is_file())
        if self.enabled:
            names = ('disk-drafts.js', 'restart-client.js') if self.initial else ('disk-drafts.js',)
            self.client = b'\n'.join(Path(__file__).with_name(name).read_bytes()
                                     for name in names)

    def page(self, body, accept):
        if not self.enabled or 'text/html' not in accept:
            return body
        token = str(uuid.uuid4())
        tag = f'<script src="/_suite/{token}/client.js"></script>'.encode()
        with self.lock:
            body, count = re.subn(rb'<meta\s+charset=[^>]+>', lambda m: m[0] + tag, body, count=1, flags=re.I)
            if count and self.initial:
                self.pages[token] = 'loading'
            return body

    def control(self, path, method, site, page_id=None):
        if not self.enabled:
            return None
        match = re.fullmatch(r'/_suite/([a-f0-9-]{36})/(client\.js|idle|editing|locked|closed|resume)', path)
        if not match:
            return None
        token, action = match.groups()
        if site not in (None, 'same-origin') or method != ('GET' if action == 'client.js' else 'POST'):
            return b'Forbidden', 403, 'text/plain'
        if action == 'client.js':
            return self.client, 200, 'text/javascript'
        if not self.initial:
            return b'running', 200, 'text/plain'
        with self.lock:
            if action == 'resume' and page_id == token:
                self.pages[token] = 'editing'
                return b'resumed', 200, 'text/plain'
            if token not in self.pages:
                return b'restarted', 200, 'text/plain'
            if action == 'closed':
                del self.pages[token]
            else:
                self.pages[token] = action
            ready = all(v in ('idle', 'locked') for v in self.pages.values())
            return (b'running' if not self.pending else b'prepare' if ready else b'waiting'), 200, 'text/plain'

    def ready(self):
        if not self.initial or time.monotonic() - self.last_check < 2:
            return False
        self.last_check = time.monotonic()
        current = revision()
        with self.lock:
            self.pending = bool(current and current != self.initial)
            return self.pending and all(v == 'locked' for v in self.pages.values())

    def restart(self):
        args = [sys.executable, *[a for a in sys.argv if a != '--open']]
        if os.name == 'nt':
            # Windows joins these with spaces and leaves the quoting to us.
            args = [subprocess.list2cmdline([a]) for a in args]
        os.execv(sys.executable, args)

    def serve_desktop(self, server):
        if not self.initial:
            server.serve_forever()
            return
        # The HTTPServer owns the accept loop. Never restart with a request in progress.
        server.daemon_threads = False
        server.timeout = .5
        while True:
            server.handle_request()
            threads = server._threads if isinstance(server._threads, list) else ()
            if self.ready() and not any(t.is_alive() for t in threads):
                server.server_close()
                self.restart()

    def serve_online(self, server, online, stop, workers):
        if not self.initial:
            server.run()
            return
        # Check between Waitress event loop iterations, before accepting another request.
        while True:
            server.asyncore.loop(timeout=.5, count=1, map=server._map, use_poll=server.adj.asyncore_use_poll)
            if not self.ready() or online.connections.pending:
                continue
            channels = list(server.active_channels.values())
            if any(c.requests or c.total_outbufs_len or c.request is not None for c in channels):
                continue
            server.close()
            for channel in channels:
                channel.close()
            server.task_dispatcher.shutdown(cancel_pending=False)
            stop.set()
            for worker in workers:
                worker.join()
            self.restart()
