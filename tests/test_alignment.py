"""The shared alignment spec in docs/alignment must match its checksums, so the
copies in the three repositories stay identical."""
import hashlib
import json
import re
import unittest
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent / "docs" / "alignment"


def text(name):
    return (FOLDER / name).read_bytes().replace(b"\r\n", b"\n")


def load(name):
    return json.loads(text(name))


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Alignment(unittest.TestCase):
    def test_files_match_their_checksums(self):
        sums = load("CHECKSUMS.json")
        names = sorted(p.name for p in FOLDER.iterdir() if p.name != "CHECKSUMS.json")
        self.assertEqual(names, sorted(sums["files"]))
        for name in names:
            self.assertEqual(sha(text(name)), sums["files"][name], name)
        whole = "".join(f"{name} {sums['files'][name]}\n" for name in names)
        self.assertEqual(sha(whole.encode()), sums["set"])

    def test_spec_is_consistent_with_itself(self):
        sums, owners = load("CHECKSUMS.json"), load("ownership.json")
        for name, record in owners["records"].items():
            self.assertIn(record["owner"], owners["modules"], name)
            self.assertNotIn(record["owner"], record["readers"], name)
        ids = load("ids.json")
        for prefix in ids["prefixes"]:
            self.assertRegex(prefix + "-0001", ids["pattern"])
        statuses = load("statuses.json")
        for values in statuses["records"].values():
            self.assertEqual(len(set(values)), len(values))
            for value in values:
                self.assertTrue(re.fullmatch(statuses["format"], value), value)
        for name in sums["files"]:
            if name.endswith(".json"):
                data = load(name)
                self.assertEqual(data.get("version", data.get("spec")), sums["version"], name)


if __name__ == "__main__":
    unittest.main()
