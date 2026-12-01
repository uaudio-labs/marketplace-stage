"""Tests for the SHA-256 the marketplace records for each .lunaaddon (no network).

Run from the repo root: python3 -I -m unittest discover -s tests
"""

import hashlib
import json
import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import build_manifest as b   # noqa: E402
import check_add_on as c     # noqa: E402

SHA = "4e68f2bab529b58ca91a0ee20e0e860b79571ceb4c1f27999713e0cca6fc3f5a"


class Download(unittest.TestCase):
    def test_download_returns_the_sha256_of_what_it_wrote(self):
        folder = tempfile.mkdtemp()
        source = pathlib.Path(folder, "a.lunaaddon")
        source.write_bytes(b"PK not really a zip" * 1000)
        target = os.path.join(folder, "b.zip")
        self.assertEqual(c.download(source.as_uri(), target), hashlib.sha256(source.read_bytes()).hexdigest())
        self.assertEqual(pathlib.Path(target).read_bytes(), source.read_bytes())

    def test_githubs_digest_must_match_the_download(self):
        asset = {"name": "a.lunaaddon", "digest": "sha256:" + SHA}
        self.assertIsNone(c.asset_digest_problem(asset, SHA))
        self.assertIsNone(c.asset_digest_problem({"name": "a.lunaaddon", "digest": "sha256:" + SHA.upper()}, SHA))
        self.assertIsNone(c.asset_digest_problem({"name": "a.lunaaddon", "digest": None}, SHA))
        self.assertIn("did not match", c.asset_digest_problem(asset, "0" * 64))


class Files(unittest.TestCase):
    def test_valid_files(self):
        self.assertIsNone(c.files_problem([{"name": "a.lunaaddon", "sha256": SHA},
                                           {"name": "B.LunaAddOn", "sha256": SHA}]))

    def test_invalid_files(self):
        for files in (None, [], {}, "x", [{"name": "a.lunaaddon"}],
                      [{"name": "a.lunaaddon", "sha256": SHA, "size": 1}],
                      [{"name": "a.zip", "sha256": SHA}],
                      [{"name": "x/a.lunaaddon", "sha256": SHA}],
                      [{"name": "a.lunaaddon", "sha256": SHA.upper()}],
                      [{"name": "a.lunaaddon", "sha256": SHA[:-1]}],
                      [{"name": "a.lunaaddon", "sha256": SHA}, {"name": "A.lunaaddon", "sha256": SHA}]):
            self.assertIsNotNone(c.files_problem(files), files)

    def test_the_comment_shows_each_files_sha256(self):
        result = {"ok": True, "full_name": "a/b", "tag": "v1", "problems": [], "review": [],
                  "files": [{"name": "b.lunaaddon", "sha256": SHA,
                             "add_ons": [{"name": "B", "id": "b", "version": "1", "manufacturer": "M"}]}]}
        self.assertIn(f"`b.lunaaddon` (SHA-256 `{SHA}`):", c.markdown(result))


class Manifest(unittest.TestCase):
    def entries(self, entry):
        folder = tempfile.mkdtemp()
        with open(os.path.join(folder, "a.b.json"), "w", encoding="utf-8") as f:
            json.dump(entry, f)
        return b.read_entries(folder)

    def test_files_are_required_and_listed_but_contact_is_not(self):
        files = [{"name": "b.lunaaddon", "sha256": SHA}]
        entries, problems = self.entries({"github": "https://github.com/a/b", "tag": "v1", "files": files,
                                          "contact": "a@example.com"})
        self.assertEqual(problems, [])
        self.assertEqual(entries, [{"github": "https://github.com/a/b", "tag": "v1", "files": files}])

        _, problems = self.entries({"github": "https://github.com/a/b", "tag": "v1"})
        self.assertIn('"files" is missing', problems[0])
        _, problems = self.entries({"github": "https://github.com/a/b", "tag": "v1", "files": [{"name": "b.lunaaddon", "sha256": "x"}]})
        self.assertIn("64 lower-case hex", problems[0])


if __name__ == "__main__":
    unittest.main()
