"""Ledger starts itself again after an update, from the folder the suite installs into."""
import json
import os
import subprocess
import tempfile
import time
import unittest
import venv
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
