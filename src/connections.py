"""Connect to another accounting system once, read it, and forget the key.

A person approves access on the other system's own site. Ledger then holds the access key in
memory for up to ten minutes, reads one company, and discards it. Nothing about the connection
is saved to disk, and restarting Ledger drops anything in progress.
"""
import base64
import hashlib
import json
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from urllib.parse import urlencode, urlsplit

if __package__:
    from .providers import PROVIDERS, ZOHO, snapshot
else:
    from providers import PROVIDERS, ZOHO, snapshot

MINUTES = 10
LARGEST = 20 * 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        """Following one could hand the access key to another site."""
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def fetch(method, url, headers, body, timeout):
    """Return (status, headers, content). Tests replace this."""
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with OPENER.open(request, timeout=timeout) as reply:
            return reply.status, reply.headers, reply.read(LARGEST + 1)
    except urllib.error.HTTPError as error:
        with error:
            return error.code, error.headers, error.read(10000)


class Client:
    """Requests to one system, within one time limit."""

    def __init__(self, label, token=None, home=None, sandbox=False, seconds=120, scheme="Bearer"):
        self.label, self.home, self.sandbox = label, home, sandbox
        self.headers = {"Accept": "application/json", "User-Agent": "Ledger"}
        if token:
            self.headers["Authorization"] = f"{scheme} {token}"
        self.until = time.monotonic() + seconds

    def too_much(self):
        return ValueError(f"There is more in {self.label} than Ledger can read at once. Use files instead.")

    def send(self, method, url, body=None, headers=None):
        for attempt in range(4):
            left = self.until - time.monotonic()
            if left <= 0:
                raise ValueError(f"{self.label} took too long to answer. Try again, or use files instead.")
            try:
                status, answer, content = fetch(method, url, {**self.headers, **(headers or {})}, body, min(left, 30))
            except (OSError, ValueError):
                # Some errors include the address, which may hold private details.
                raise ValueError(f"Ledger couldn't reach {self.label}. Check the server's internet access and try again.") from None
            if status != 429 or attempt == 3:
                break
            wait = str(answer.get("Retry-After") or "")
            time.sleep(min(int(wait) if wait.isdigit() else 2 ** attempt, 20, max(self.until - time.monotonic(), 0)))
        if status in (401, 403):
            raise ValueError(f"{self.label} refused access. Check that your account there can see reports, then connect again.")
        if status == 429:
            raise ValueError(f"{self.label} is limiting requests right now. Try again in a few minutes.")
        if not 200 <= status < 300:
            raise ValueError(f"{self.label} returned an error ({status}). Try again, or use files instead.")
        if len(content) > LARGEST:
            raise self.too_much()
        try:
            return json.loads(content or b"{}")
        except ValueError:
            raise ValueError(f"{self.label} sent an answer Ledger couldn't read.") from None

    def get(self, url, **query):
        return self.send("GET", url + ("?" + urlencode(query) if query else ""))

    def post(self, url, data, headers=None):
        return self.send("POST", url, json.dumps(data).encode(), {"Content-Type": "application/json", **(headers or {})})

    def form(self, url, data, headers=None):
        return self.send("POST", url, urlencode(data).encode(), {"Content-Type": "application/x-www-form-urlencoded", **(headers or {})})


class Connections:
    def __init__(self, origin, settings):
        """settings: a function like os.environ.get, holding each system's app ID and secret."""
        self.callback = origin + "/connect/callback"
        self.leaving = []
        self.keys, self.pending, self.lock, self.busy = {}, {}, threading.Lock(), threading.BoundedSemaphore(3)
        for name, provider in PROVIDERS.items():
            prefix = f"LEDGER_{name.upper().replace('-', '_')}_"
            key, secret = settings(prefix + "ID"), settings(prefix + "SECRET")
            if provider.get("authorize") and key and secret:
                self.keys[name] = (key, secret)
        self.sandbox = settings("LEDGER_QUICKBOOKS_SANDBOX") == "1"

    def options(self):
        return [dict(id=name, name=p["name"], files=p["files"], ready=name in self.keys or bool(p.get("key")),
                     key=bool(p.get("key")), can=bool(p.get("read")), ask=p["ask"][1:3] if p.get("ask") else None)
                for name, p in PROVIDERS.items()]

    def start(self, user, company, name, day, home=None, key=None):
        provider = PROVIDERS.get(name) if isinstance(name, str) else None
        if not provider or not (name in self.keys or provider.get("key")):
            raise ValueError("That connection isn't set up on this server. Use files instead.")
        try:
            # The person's own date can be a day either side of the server's.
            if abs(date.fromisoformat(day) - date.today()) > timedelta(days=1):
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError("Check the date on this computer.") from None
        if provider.get("ask"):
            home = home.strip().removeprefix("https://").rstrip("/") if isinstance(home, str) else ""
            home = home.lower() if provider.get("key") else home
            if not re.fullmatch(provider["ask"][3], home):
                raise ValueError(f"Check the {provider['ask'][1]}.")
            if name == "netsuite":
                home = home.lower().replace("_", "-")
        else:
            home = provider.get("home")
        job = dict(user=user, company=company, name=name, day=min(day, date.today().isoformat()), home=home, until=time.monotonic() + MINUTES * 60)
        if provider.get("key"):
            if not isinstance(key, str) or not re.fullmatch(r"[!-~]{16,300}", key.strip()):
                raise ValueError("Paste the API key from Odoo.")
            job["token"] = key.strip()
            return dict(id=self.keep(job))
        job["verifier"] = secrets.token_urlsafe(48)
        state = self.keep(job)
        query = dict(response_type="code", client_id=self.keys[name][0], redirect_uri=self.callback, state=state,
                     scope=provider["scope"].replace(" ", provider.get("scope_joiner", " ")), **provider.get("extra", {}))
        if provider.get("pkce"):
            digest = hashlib.sha256(job["verifier"].encode()).digest()
            query.update(code_challenge=base64.urlsafe_b64encode(digest).rstrip(b"=").decode(), code_challenge_method="S256")
        return dict(url=provider["authorize"].format(home=home) + "?" + urlencode(query))

    def keep(self, job):
        with self.lock:
            # Starting over ends the earlier attempt, which also frees its place.
            self.drop(lambda j: (j["user"], j["company"]) == (job["user"], job["company"]))
            if len(self.pending) >= 200:
                raise ValueError("Too many connections are in progress. Try again in a few minutes.")
            key = secrets.token_urlsafe(32)
            self.pending[key] = job
            return key

    def drop(self, ended):
        """Forget jobs now, and set aside any access for cancel(). Call with the lock held."""
        for key in [k for k, j in self.pending.items() if ended(j)]:
            job = self.pending.pop(key)
            if "token" in job:
                self.leaving.append(dict(job, until=time.monotonic() + 60))

    def sweep(self):
        """Forget access that was never used. Makes no requests, so nothing can hold it up."""
        now = time.monotonic()
        with self.lock:
            self.drop(lambda j: j["until"] <= now)
            self.leaving = [j for j in self.leaving if j["until"] > now]

    def cancel(self):
        """Ask the other systems to cancel forgotten access. After a minute's wait, Ledger just discards it."""
        while True:
            with self.lock:
                if not self.leaving:
                    return
                job = self.leaving.pop(0)
            self.disconnect(job, PROVIDERS[job["name"]])

    def start_cleaning(self):
        def repeat(work):
            while True:
                time.sleep(5)
                try:
                    work()
                except Exception as error:
                    print(f"Connection cleanup failed: {type(error).__name__}", file=sys.stderr, flush=True)
        for work in (self.sweep, self.cancel):
            threading.Thread(target=repeat, args=(work,), daemon=True).start()

    def take(self, key, user, company=None):
        """Remove and return a job, if it belongs to this person. Each step can happen once."""
        with self.lock:
            job = self.pending.get(key) if isinstance(key, str) else None
            if not job or job["until"] < time.monotonic() or job["user"] != user or company not in (None, job["company"]):
                raise ValueError("That connection has expired. Start it again.")
            return self.pending.pop(key)

    def finish(self, user, query):
        """The person came back from the other system. Returns the company and a key for read()."""
        job = self.take(query.get("state"), user)
        name, provider = job["name"], PROVIDERS[job["name"]]
        try:
            if "token" in job or not query.get("code"):
                raise ValueError(f"{provider['name']} wasn't connected. Nothing was read.")
            if name == "zoho" and query.get("accounts-server"):
                job["home"] = query["accounts-server"].rstrip("/")
                if job["home"] not in ZOHO:
                    raise ValueError("Ledger can't connect to that Zoho region yet. Use files instead.")
            if name == "quickbooks":
                if not re.fullmatch(r"\d{1,30}", query.get("realmId", "")):
                    raise ValueError("QuickBooks didn't say which company to read. Connect again.")
                job["org"] = query["realmId"]
            app_id, secret = self.keys[name]
            data = dict(grant_type="authorization_code", code=query["code"], redirect_uri=self.callback)
            if provider.get("pkce"):
                data["code_verifier"] = job["verifier"]
            client, headers = Client(provider["name"], seconds=40), {}
            if provider["token_style"] == "basic":
                headers["Authorization"] = "Basic " + base64.b64encode(f"{app_id}:{secret}".encode()).decode()
            else:
                data.update(client_id=app_id, client_secret=secret)
            url = provider["token"].format(home=job["home"])
            if url.startswith("/"):
                url = job["home"] + url
            answer = (client.post if provider["token_style"] == "json" else client.form)(url, data, headers)
            if not isinstance(answer, dict) or not isinstance(answer.get("access_token"), str):
                raise ValueError(f"{provider['name']} didn't give access. Connect again.")
            job["token"], job["refresh"] = answer["access_token"], answer.get("refresh_token")
        except ValueError as error:
            job["problem"] = str(error)
        return job["company"], self.keep(job)

    def read(self, user, company, key, org=None):
        """Read the other system. With several companies there, first returns the list to choose from."""
        job = self.take(key, user, company)
        if job.get("problem"):
            raise ValueError(job["problem"])
        provider = PROVIDERS[job["name"]]
        if "token" not in job:
            raise ValueError("Finish connecting on the other site first.")
        client = Client(provider["name"], job["token"], job["home"], self.sandbox, scheme=provider.get("scheme", "Bearer"))
        if not self.busy.acquire(timeout=5):
            self.keep(job)
            raise ValueError("Ledger is busy with other connections. Try again in a minute.")
        done = True
        try:
            choices = job.get("choices")
            if choices is None and provider.get("orgs"):
                choices = provider["orgs"](client)
                if not choices:
                    raise ValueError(f"No companies were found in {provider['name']}.")
                job["choices"] = choices
            if choices:
                if org is None and len(choices) > 1:
                    done = False
                    return dict(id=self.keep(job), choose=[dict(id=c[0], name=c[1] or "Unnamed") for c in choices])
                chosen = choices[0] if org is None else next((c for c in choices if c[0] == org), None)
                if not chosen:
                    raise ValueError("Choose one of the companies listed.")
                target = chosen[0]
            else:
                target = job.get("org")
            return snapshot(job["name"], client, target, job["day"])
        except (KeyError, TypeError, IndexError, AttributeError) as error:
            raise ValueError(f"{provider['name']} sent something Ledger didn't expect. Use files instead, and report this.") from error
        finally:
            self.busy.release()
            if done:
                self.disconnect(job, provider)

    def disconnect(self, job, provider):
        """Ask the other system to cancel the access too. The key is forgotten either way."""
        client = Client(provider["name"], job["token"], seconds=10)
        try:
            if job["name"] == "xero":
                for choice in job.get("choices") or provider["orgs"](client):
                    client.send("DELETE", f"https://api.xero.com/connections/{choice[2]}")
            elif provider.get("revoke"):
                app_id, secret = self.keys[job["name"]]
                token = job.get("refresh") or job["token"]
                if provider["token_style"] == "basic":
                    login = base64.b64encode(f"{app_id}:{secret}".encode()).decode()
                    client.post(provider["revoke"], dict(token=token), {"Authorization": "Basic " + login})
                else:
                    send = client.post if provider["token_style"] == "json" else client.form
                    send(provider["revoke"], dict(client_id=app_id, client_secret=secret, token=token))
        except (ValueError, KeyError, TypeError, AttributeError):
            pass
