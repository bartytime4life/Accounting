"""The shared data root described in docs/alignment/data-root.md: one folder, outside any
synced folder, that holds Ledger's data and backups beside the other modules' data."""
import json
import re
from pathlib import Path

RULES = json.loads((Path(__file__).resolve().parent.parent / "docs" / "alignment" / "conventions.json")
                   .read_text(encoding="utf-8"))
EXACT = ("dropbox", "google drive", "googledrive", "my drive")
STARTS = ("dropbox (", "onedrive", "googledrive-")
SWITCHES = {"intake", "exports", "backup", "bridge"}


def synced(path):
    """The part of a path that names a Dropbox, OneDrive or Google Drive folder, or None."""
    for part in re.split(r"[\\/]+", str(path)):
        name = part.lower()
        if name in EXACT or name.startswith(STARTS):
            return part
    return None


def check_site(site):
    """Return the site settings, or raise ValueError naming the first rule they break."""
    def text(value, limit):
        return isinstance(value, str) and 0 < len(value) <= limit

    def fail(reason):
        raise ValueError(f"site.json is not valid: {reason}.")

    if not isinstance(site, dict):
        fail("it must be one object")
    if not isinstance(site.get("spec"), str) or not re.fullmatch(r"\d+\.\d+\.\d+", site["spec"], re.ASCII):
        fail("spec must be a version such as 0.2.0")
    if not text(site.get("site"), 40) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", site["site"]):
        fail("site must be lower-case letters, digits and single hyphens")
    if not text(site.get("name"), 80):
        fail("name must be 1 to 80 characters")
    supported = RULES["money"]["supported_now"]
    if not isinstance(site.get("currency"), str) or site["currency"] not in supported:
        fail("currency must be " + " or ".join(supported))
    zone = site.get("time_zone")
    if not isinstance(zone, str) or not re.fullmatch(r"UTC|[A-Za-z_]+(/[A-Za-z0-9_+-]+){1,2}", zone):
        fail("time_zone must be UTC or a name such as America/Chicago")
    level, suite = site.get("level"), site.get("suite", "")
    if type(level) is not int or level not in (1, 2, 3):
        fail("level must be 1, 2 or 3")
    if (suite is not None) if level == 1 else (not isinstance(suite, str) or suite not in ("microsoft", "google")):
        fail("suite must be null at level 1 and microsoft or google above it")
    box = site.get("dropbox")
    if not isinstance(box, dict) or set(box) != SWITCHES or any(type(value) is not bool for value in box.values()):
        fail("dropbox must hold true or false for intake, exports, backup and bridge")
    return site


def read_site(root):
    file = Path(root) / "site.json"
    if not file.exists():
        return None
    try:
        site = json.loads(file.read_text(encoding="utf-8-sig"))
    except ValueError:
        raise ValueError("site.json is not valid: it could not be read as JSON.") from None
    return check_site(site)


def locate(root, module, file, legacy=None):
    """Where a module keeps its data and backups inside the data root.

    `legacy` is where `file` lived before a data root was set. Returns (folder, backups, site).
    """
    root = Path(root)
    if not root.is_absolute():
        raise ValueError(f"The data root must be a full path. Found: {root}")
    sync = synced(root)
    if sync:
        raise ValueError(f"The data root {root} is inside a synced folder ({sync}). Choose a folder on this "
                         "computer's own disk that Dropbox, OneDrive and Google Drive do not sync.")
    site = read_site(root)
    folder = root / module
    if not (folder / file).exists() and legacy and Path(legacy).exists():
        raise ValueError(f"Existing data was found at {Path(legacy).parent} and none at {folder}. Stop the app, "
                         "move the data there, then start again. Nothing was changed.")
    return folder, root / "snapshots" / module, site
