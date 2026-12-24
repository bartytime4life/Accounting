"""Ledger starts itself again after an update, from the folder the suite installs into, and keeps unfinished forms."""
import importlib.util
import json
import os
import re
import subprocess
import tempfile
import time
import unittest
import venv
from pathlib import Path
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[1] / "src"
SCRIPT = """import json, os, sys
sys.path.insert(0, os.environ["LEDGER_TEST_SRC"])
from suite_restart import Guard
if "LEDGER_TEST_AGAIN" not in os.environ:
    os.environ["LEDGER_TEST_AGAIN"] = "1"
    Guard().restart()
with open("started.tmp", "w", encoding="utf-8") as file:
    json.dump([sys.executable, sys.argv], file)
os.replace("started.tmp", "started.json")
"""


class RestartingTest(unittest.TestCase):
    def test_standalone_drafts_without_enrollment(self):
        import sys
        with patch.object(sys, "path", [str(SRC), *sys.path]):
            from suite_restart import Guard
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"LOCALAPPDATA": tmp}), patch.object(Path, "home", return_value=Path(tmp)):
            guard = Guard()
            body = guard.page(b'<meta charset="utf-8">', "text/html")
            self.assertIn(b"/_suite/", body)
            self.assertEqual(guard.client, (SRC / "disk-drafts.js").read_bytes())
            self.assertFalse(guard.pages)
            self.assertFalse(guard.ready())

    def test_paths_with_spaces(self):
        # The installer uses a folder named "Business Suite", with Ledger's Python in the same folder.
        with tempfile.TemporaryDirectory(prefix="Business Suite ", ignore_cleanup_errors=True) as tmp:
            home = Path(tmp).resolve()
            venv.create(home / ".venv", symlinks=os.name != "nt")
            python = home / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
            script, started, log = home / "online.py", home / "started.json", home / "log.txt"
            script.write_text(SCRIPT, encoding="utf-8")
            with log.open("wb") as output:
                subprocess.run([python, script, "--open", "two words"], cwd=home, stdout=output, stderr=output, timeout=60,
                               env=dict(os.environ, LEDGER_TEST_SRC=str(SRC), PYTHONDONTWRITEBYTECODE="1"))
                # On Windows the old process ends before the new one has started.
                until = time.monotonic() + 20
                while not started.exists() and time.monotonic() < until:
                    time.sleep(.1)
            self.assertTrue(started.exists(), "Ledger did not start again. " + log.read_text(errors="replace"))
            executable, arguments = json.loads(started.read_text("utf-8"))
            self.assertEqual(Path(executable), python)
            self.assertEqual(arguments, [str(script), "two words"])


class ServerFormsTest(unittest.TestCase):
    """Unfinished forms are kept in the home folder. A server can only write to its data folder, so the two are the same."""

    def test_docker(self):
        settings = dict(re.findall(r"\b([A-Z_]+)=(\S+)", (SRC.parent / "Dockerfile").read_text("utf-8")))
        self.assertEqual(settings["HOME"], settings["LEDGER_DATA"])

    def test_windows(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, ProgramData=tmp):
            spec = importlib.util.spec_from_file_location("ledger_run", SRC.parent / "deploy/windows/run.py")
            run = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(run)
            run.HOME.mkdir()
            (run.HOME / "settings.env").write_text("LEDGER_URL=https://books.example.com\n", encoding="utf-8")
            run.load_settings()
            self.assertEqual(os.environ["USERPROFILE"], os.environ["LEDGER_DATA"])


if __name__ == "__main__":
    unittest.main()
