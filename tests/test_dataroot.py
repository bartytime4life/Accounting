"""The data root code must give the answers listed in the shared spec, refuse unsafe folders
and never start empty beside existing data."""
import json
import tempfile
import unittest
from pathlib import Path

from src import dataroot, online

SPEC = Path(__file__).resolve().parent.parent / "docs" / "alignment"
CASES = json.loads((SPEC / "data-root.cases.json").read_text(encoding="utf-8"))


class DataRoot(unittest.TestCase):
    def folder(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        return Path(place.name).resolve()

    def test_site_cases_from_the_shared_spec(self):
        for case in CASES["sites"]:
            with self.subTest(case["why"]):
                if case["valid"]:
                    self.assertIs(dataroot.check_site(case["site"]), case["site"])
                else:
                    with self.assertRaisesRegex(ValueError, "site.json is not valid"):
                        dataroot.check_site(case["site"])
        for value in CASES["not_an_object"]:
            with self.assertRaisesRegex(ValueError, "site.json is not valid"):
                dataroot.check_site(value)

    def test_currencies_match_the_shared_spec(self):
        rules = json.loads((SPEC / "conventions.json").read_text(encoding="utf-8"))
        self.assertEqual(list(dataroot.CURRENCIES), rules["money"]["supported_now"])

    def test_the_module_needs_nothing_outside_src(self):
        # Installed servers copy only src, so importing must not read the docs folder.
        source = (Path(dataroot.__file__)).read_text(encoding="utf-8")
        self.assertNotIn('"docs"', source)

    def test_synced_folder_cases_from_the_shared_spec(self):
        for case in CASES["paths"]:
            with self.subTest(case["path"]):
                self.assertEqual(bool(dataroot.synced(case["path"])), case["synced"])

    def test_a_data_root_places_data_and_backups(self):
        root = self.folder()
        folder, backups, site = dataroot.locate(root, "ledger", "directory.sqlite3", root / "none")
        self.assertEqual((folder, backups, site), (root / "ledger", root / "snapshots" / "ledger", None))
        (root / "site.json").write_text("\ufeff" + (SPEC / "site.example.json").read_text(encoding="utf-8"),
                                        encoding="utf-8")
        self.assertEqual(dataroot.locate(root, "ledger", "directory.sqlite3")[2]["site"], "prairie-test")

    def test_unsafe_data_roots_are_refused(self):
        root = self.folder()
        with self.assertRaisesRegex(ValueError, "full path"):
            dataroot.locate("relative/folder", "ledger", "directory.sqlite3")
        with self.assertRaisesRegex(ValueError, "synced folder"):
            dataroot.locate(root / "Dropbox" / "site", "ledger", "directory.sqlite3")
        self.assertFalse((root / "Dropbox").exists())
        (root / "site.json").write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "could not be read"):
            dataroot.locate(root, "ledger", "directory.sqlite3")
        (root / "site.json").write_text(json.dumps({**CASES["sites"][0]["site"], "currency": "EUR"}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "currency"):
            dataroot.locate(root, "ledger", "directory.sqlite3")

    def test_existing_data_elsewhere_stops_an_empty_start(self):
        root = self.folder()
        old = root / "old" / "directory.sqlite3"
        old.parent.mkdir()
        old.write_text("data")
        fresh = root / "site"
        fresh.mkdir()
        with self.assertRaisesRegex(ValueError, "Existing data was found"):
            dataroot.locate(fresh, "ledger", "directory.sqlite3", old)
        self.assertFalse((fresh / "ledger").exists())
        (fresh / "ledger").mkdir()
        (fresh / "ledger" / "directory.sqlite3").write_text("moved")
        self.assertEqual(dataroot.locate(fresh, "ledger", "directory.sqlite3", old)[0], fresh / "ledger")

    def test_the_server_storage_follows_the_settings(self):
        root, default = self.folder(), self.folder() / "online"
        chosen = lambda **env: online.storage(env.get, default)
        self.assertEqual(chosen(), (str(default), None))
        self.assertEqual(chosen(LEDGER_DATA_ROOT=str(root)),
                         (str(root / "ledger"), str(root / "snapshots" / "ledger")))
        self.assertEqual(chosen(LEDGER_DATA_ROOT=str(root), LEDGER_BACKUPS="/elsewhere"),
                         (str(root / "ledger"), "/elsewhere"))
        self.assertEqual(chosen(LEDGER_DATA_ROOT=str(root / "Dropbox"), LEDGER_DATA="/own"), ("/own", None))
        with self.assertRaisesRegex(ValueError, "synced folder"):
            chosen(LEDGER_DATA_ROOT=str(root / "OneDrive - Test"))
        default.mkdir()
        (default / "directory.sqlite3").write_text("data")
        with self.assertRaisesRegex(ValueError, "Existing data was found"):
            chosen(LEDGER_DATA_ROOT=str(root))


if __name__ == "__main__":
    unittest.main()
