"""Tests for the "Release tag" field: check_add_on.py checks the tagged release and pins
it in the entry, and build_manifest.py accepts the pin. GitHub is faked (no network).

Run from the repo root: python3 -I -m unittest discover -s tests
"""

import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import build_manifest as b   # noqa: E402
import check_add_on as c     # noqa: E402

REPO = "https://github.com/someone/tidy"
MANIFEST = {"name": "Tidy Tracks", "id": "com.example.tidy", "html": "index.html", "width": 400, "height": 300}


def lunaaddon_bytes():
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "tidy.lunaaddon")
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("manifest.json", json.dumps(MANIFEST))
        archive.writestr("index.html", "<p>Tidy Tracks</p>")
    with open(path, "rb") as f:
        data = f.read()
    shutil.rmtree(folder)
    return data


DATA = lunaaddon_bytes()
SHA256 = hashlib.sha256(DATA).hexdigest()


def asset(name="Tidy.lunaaddon", digest="sha256:" + SHA256):
    return {"name": name, "size": len(DATA), "digest": digest, "browser_download_url": "https://example.com/" + name}


def release(tag, assets=None, **flags):
    return {"tag_name": tag, "name": tag, "body": "", "assets": [asset()] if assets is None else assets, **flags}


class FakeGitHub:
    """api_get and download for a public repo with a latest release and tagged ones."""

    def __init__(self, latest, tagged):
        self.latest, self.tagged, self.paths = latest, tagged, []

    def api_get(self, path):
        self.paths.append(path)
        if path == "/repos/someone/tidy":
            return 200, {"full_name": "someone/tidy", "private": False, "visibility": "public"}
        if path == "/repos/someone/tidy/releases/latest":
            return 200, self.latest
        prefix = "/repos/someone/tidy/releases/tags/"
        if path.startswith(prefix) and path[len(prefix):] in self.tagged:
            return 200, self.tagged[path[len(prefix):]]
        return 404, None

    @staticmethod
    def download(url, path):
        with open(path, "wb") as f:
            f.write(DATA)
        return SHA256


def run(tag=None, registry=None, latest=None, tagged=None):
    github = FakeGitHub(latest or release("v2.0.0"), tagged if tagged is not None else {"v1.0.0": release("v1.0.0")})
    with mock.patch.object(c, "api_get", github.api_get), mock.patch.object(c, "download", github.download):
        result = c.check(REPO, registry, contact="me@example.com", tag=tag)
    result["comment"] = c.markdown(result)
    return result, github.paths


def registry(entry):
    folder = tempfile.mkdtemp()
    with open(os.path.join(folder, "someone.tidy.json"), "w", encoding="utf-8") as f:
        json.dump(entry, f)
    return folder


class NoTag(unittest.TestCase):
    """A blank or missing field keeps today's behavior: the latest release, no pin."""

    def test_the_latest_release_is_checked_and_nothing_is_pinned(self):
        result, paths = run()
        self.assertTrue(result["ok"], result["problems"])
        self.assertIn("/repos/someone/tidy/releases/latest", paths)
        self.assertEqual(result["entry"], {"github": REPO, "tag": "v2.0.0", "contact": "me@example.com"})
        self.assertNotIn("Tag `", result["comment"])

    def test_a_listed_repo_at_its_latest_release_is_refused_as_before(self):
        result, _ = run(registry=registry({"github": REPO, "tag": "v2.0.0"}))
        self.assertFalse(result["ok"])
        self.assertIn("already in the marketplace with its latest release (v2.0.0)", result["problems"][0])

    def test_a_listed_repo_with_a_newer_latest_release_is_an_update_as_before(self):
        result, _ = run(registry=registry({"github": REPO, "tag": "v1.0.0"}))
        self.assertTrue(result["ok"], result["problems"])
        self.assertEqual(result["listed_tag"], "v1.0.0")
        self.assertNotIn("release", result["entry"])

    def test_a_blank_or_missing_field_reads_as_no_tag(self):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "event.json")
        for body in ("### GitHub repository\n\n" + REPO + "\n\n### Release tag\n\n_No response_\n\n### Contact e-mail\n\na@b.co",
                     "### GitHub repository\n\n" + REPO + "\n\n### Contact e-mail\n\na@b.co"):
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"issue": {"body": body}}, f)
            self.assertIsNone(c.field_from_issue(path, c.TAG_FIELD))
            self.assertEqual(c.field_from_issue(path, c.CONTACT_FIELD), "a@b.co")


class Tag(unittest.TestCase):
    def test_the_tagged_release_is_checked_and_pinned(self):
        result, paths = run(tag="v1.0.0")
        self.assertTrue(result["ok"], result["problems"])
        self.assertIn("/repos/someone/tidy/releases/tags/v1.0.0", paths)
        self.assertNotIn("/repos/someone/tidy/releases/latest", paths)
        self.assertEqual(list(result["entry"]), ["github", "tag", "release", "contact"])
        self.assertEqual(result["entry"]["tag"], "v1.0.0")
        self.assertEqual(result["entry"]["release"], {"tag": "v1.0.0", "asset": "Tidy.lunaaddon", "sha256": SHA256})

    def test_the_comment_keeps_its_first_line_and_adds_the_tag(self):
        result, _ = run(tag="v1.0.0")
        lines = result["comment"].split("\n")
        self.assertEqual(lines[0], "✅ **someone/tidy** (v1.0.0) passed the marketplace checks.")
        self.assertEqual(lines[2], "Tag `v1.0.0`")

    def test_a_tag_with_a_slash_is_escaped_in_the_api_path(self):
        _, paths = run(tag="release/1.0", tagged={"release%2F1.0": release("release/1.0")})
        self.assertIn("/repos/someone/tidy/releases/tags/release%2F1.0", paths)

    def test_a_listed_repo_with_another_tag_is_an_update(self):
        result, _ = run(tag="v1.0.0", registry=registry({"github": REPO, "tag": "v0.9.0", "contact": "old@example.com"}))
        self.assertTrue(result["ok"], result["problems"])
        self.assertEqual(result["listed_tag"], "v0.9.0")
        self.assertIn("updating v0.9.0", result["comment"].split("\n")[0])
        self.assertEqual(result["entry"]["contact"], "me@example.com")
        self.assertIn("release", result["entry"])

    def test_a_listed_repo_at_the_same_tag_is_refused(self):
        result, _ = run(tag="v1.0.0", registry=registry({"github": REPO, "tag": "v1.0.0"}))
        self.assertFalse(result["ok"])
        self.assertIn("already in the marketplace at v1.0.0", result["problems"][0])

    def test_refusals(self):
        cases = {
            "no such tag": (dict(tag="v9.9.9"), "no published release with the tag v9.9.9"),
            "not a tag": (dict(tag="a b"), "is not a tag name"),
            "pre-release": (dict(tag="v1.0.0", tagged={"v1.0.0": release("v1.0.0", prerelease=True)}), "draft or pre-release"),
            "two files": (dict(tag="v1.0.0", tagged={"v1.0.0": release("v1.0.0", [asset("A.lunaaddon"), asset("B.lunaaddon")])}),
                          "has 2 .lunaaddon files"),
            "no digest": (dict(tag="v1.0.0", tagged={"v1.0.0": release("v1.0.0", [asset(digest=None)])}), "no sha256 digest"),
            "wrong digest": (dict(tag="v1.0.0", tagged={"v1.0.0": release("v1.0.0", [asset(digest="sha256:" + "0" * 64)])}),
                             "does not match its GitHub digest"),
        }
        for name, (kwargs, problem) in cases.items():
            with self.subTest(name):
                result, _ = run(**kwargs)
                self.assertFalse(result["ok"])
                self.assertTrue(any(problem in p for p in result["problems"]), result["problems"])
                self.assertIn("Fix the repository or the release", result["comment"])


class Manifest(unittest.TestCase):
    PIN = {"tag": "v1.0.0", "asset": "Tidy.lunaaddon", "sha256": SHA256}

    def test_release_is_optional_and_copied_into_the_manifest(self):
        entries, problems = b.read_entries(registry({"github": REPO, "tag": "v1.0.0", "release": self.PIN, "contact": "a@b.co"}))
        self.assertEqual(problems, [])
        self.assertEqual(entries, [{"github": REPO, "tag": "v1.0.0", "release": self.PIN}])
        entries, problems = b.read_entries(registry({"github": REPO, "tag": "v1.0.0"}))
        self.assertEqual((entries, problems), ([{"github": REPO, "tag": "v1.0.0"}], []))

    def test_a_bad_release_is_refused(self):
        for release_ in ({**self.PIN, "tag": "v2"}, {**self.PIN, "sha256": "ABC"}, {**self.PIN, "asset": "x/Tidy.lunaaddon"},
                         {"tag": "v1.0.0"}, "v1.0.0"):
            with self.subTest(release_):
                _, problems = b.read_entries(registry({"github": REPO, "tag": "v1.0.0", "release": release_}))
                self.assertEqual(len(problems), 1)


if __name__ == "__main__":
    unittest.main()
