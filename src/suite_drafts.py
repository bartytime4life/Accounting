"""Draft snapshots, separate from posted records and full archive destinations."""
from pathlib import Path
from uuid import uuid4
import ctypes
import hashlib
import json
import os
import re
import threading
import time

HOME = Path.home() / "Central Storage Backups"
LIMIT = 1048576
SLOT = r"[0-9]{1,10}(?:-[0-9]{1,10}){3}"
NAME = re.compile(r"[a-f0-9]{64}_" + SLOT + r"\.json")
LOCK = threading.RLock()
FOLDER = "Business Suite Drafts"


def read(path):
    if path.is_symlink() or path.stat().st_size > LIMIT:
        raise ValueError("Invalid draft file")
    return json.loads(path.read_bytes())


def put(path, value):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.parent.is_symlink() or path.parent.is_junction():
        raise ValueError("Linked draft directory")
    tmp = path.with_name(uuid4().hex + ".part")
    try:
        with tmp.open("x", encoding="utf8") as out:
            json.dump(value, out, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            out.flush()
            os.fsync(out.fileno())
        if tmp.stat().st_size > LIMIT:
            raise ValueError("Draft too large")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def connect(parent, home=HOME):
    parent = Path(parent)
    if not parent.is_absolute() or not parent.is_dir():
        raise ValueError("Select your private Google Drive folder")
    root = parent / FOLDER
    if root.resolve().is_relative_to(home.resolve()) or root.is_symlink() or root.is_junction():
        raise ValueError("Choose a separate private folder")
    marker = root / "workspace.json"
    if not marker.exists():
        put(marker, {"space": uuid4().hex})
    space = read(marker)["space"]
    if not re.fullmatch("[a-f0-9]{32}", space):
        raise ValueError("Invalid draft workspace")
    put(home / "draft-sync.json", {"space": space, "folder": str(root)})
    return root


def drive_folders():
    for letter in "GHIJKLMNOPQRSTUVWXYZDEF":
        root = Path(letter + ":/")
        label = ctypes.create_unicode_buffer(256)
        if (ctypes.windll.kernel32.GetDriveTypeW(str(root)) == 3 and
                ctypes.windll.kernel32.GetVolumeInformationW(str(root), label, 256, None, None, None, None, 0) and
                label.value == "Google Drive" and (root / ".shortcut-targets-by-id").is_dir()):
            yield root / "My Drive"


def cloud(home=HOME):
    config = home / "draft-sync.json"
    if not config.exists():
        # Only reconnect a Drive workspace already enabled by its owner.
        if home != HOME or os.name != "nt" or not (Path(os.environ.get("LOCALAPPDATA", "")) / "Google/DriveFS").is_dir():
            return None
        choices = [p for p in drive_folders() if (p / FOLDER / "workspace.json").is_file()]
        if len(choices) != 1:
            return None
        connect(choices[0], home)
    cfg = read(config)
    if not cfg.get("folder"):
        return None
    root = Path(cfg["folder"])
    if not root.is_absolute() or root.is_symlink() or root.is_junction() or read(root / "workspace.json")["space"] != cfg["space"]:
        raise ValueError("Google Drive draft folder unavailable")
    return root / "records"


def records(folder, prefix=""):
    if not folder or not folder.is_dir():
        return {}
    if folder.is_symlink() or folder.is_junction():
        raise ValueError("Invalid draft folder")
    found = {}
    for path in folder.glob(prefix + "*.json"):
        if NAME.fullmatch(path.name):
            value = read(path)
            if isinstance(value, dict) and type(value.get("time")) is int:
                found[path.name] = value
    return found


def sync(home=HOME, prefix=""):
    local = home / "Drafts"
    rows = records(local, prefix)
    try:
        remote = cloud(home)
        if remote is None:
            return rows, "Local only"
        other = records(remote, prefix)
        for name in rows.keys() | other.keys():
            left, right = rows.get(name), other.get(name)
            if left == right:
                continue
            if not left or (right and right["time"] > left["time"]):
                put(local / name, right)
                rows[name] = right
            elif not right or left["time"] > right["time"]:
                put(remote / name, left)
        return rows, "Google Drive folder connected"
    except (OSError, ValueError, TypeError, KeyError):
        return rows, "Google Drive unavailable, local drafts retained"


def scope(identity):
    return hashlib.sha256(json.dumps(identity, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest() + "_"


def exchange(identity, payload, home=HOME):
    prefix = scope(identity)
    app = {"Ledger": "Accounting", "Central": "Central Storage Backup"}.get(identity[0], identity[0])
    with LOCK:
        rows, status = sync(home, prefix)
        for key, item in rows.items():
            if not item.get("app"):
                item["app"] = app
                put(home / "Drafts" / key, item)
        if "slot" in payload:
            slot, value = payload["slot"], payload["entry"]
            if not isinstance(slot, str) or not re.fullmatch(SLOT, slot) or not isinstance(value, dict):
                raise ValueError("Invalid draft")
            if type(value.get("time")) is not int or not 0 < value["time"] <= time.time()*1000 + 86400000:
                raise ValueError("Invalid draft timestamp")
            if not value.get("deleted") and not isinstance(value.get("items"), list):
                raise ValueError("Invalid draft fields")
            name = prefix + slot + ".json"
            old = rows.get(name)
            if not old or old["time"] < value["time"]:
                put(home / "Drafts" / name, dict(value, app=app))
                _, status = sync(home, prefix)
            return {"status": status}
        return {"status": status, "entries": {k[len(prefix):-5]: v for k, v in rows.items()}}


def ledger(payload, owner=None, company=None, role=None, account=None):
    try:
        expected = ["Ledger", f"/c/{company}/" if company is not None else "/",
                    str(owner) if owner is not None else None, role]
        if not isinstance(payload, dict) or payload.get("owner") != expected:
            return {"error": "Account changed"}, 403
        return exchange(["Ledger", company, account, role], payload), 200
    except (ValueError, KeyError, OSError, TypeError):
        return {"error": "Unable to store draft"}, 400


def snapshot(store, target):
    rows, status = sync(store)
    for name, entry in rows.items():
        put(target / "drafts" / name, entry)
    return sum(not row.get("deleted") for row in rows.values()), status


def panel(home, slot, values=None):
    identity = ["Central", "destinations"]
    number = "-".join(str(int(slot.hex[i:i+8], 16)) for i in range(0, 32, 8))
    if values is None:
        return exchange(identity, {}, home)["entries"].get(number)
    stamp = time.time_ns() // 1_000_000
    entry = {"time": stamp, "items": [], "destinations": values} if values else {"time": stamp, "deleted": True}
    return exchange(identity, {"slot": number, "entry": entry}, home)
