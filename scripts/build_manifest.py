#!/usr/bin/env python3
"""Builds manifest.json, the list LUNA reads, from the entries in add_ons/.

Each add_ons/<owner>.<repo>.json (lower case) holds one entry:
    { "github": "https://github.com/<owner>/<repo>", "tag": "<release tag>",
      "files": [ { "name": "<file>.lunaaddon", "sha256": "<hex>" }, ... ] }
where "tag" is the tag of the release check_add_on.py checked when the Add On was
submitted and "files" names every .lunaaddon of that release with its SHA-256, with an
optional "private": true for a repo only developers signed in to the GitHub CLI can
read, and an optional "contact": the submitter's e-mail, for maintainers.
The manifest lists them in file name order, with "github", "tag", "files" and "private"
but without "contact", which is for maintainers only:
    { "add_ons": [ <entry>, ... ] }

Usage:
    build_manifest.py [add_ons] [manifest.json]
    build_manifest.py --check [add_ons]     # only checks the entries

Exits 1, writing nothing, when an entry is not valid JSON, has fields other than
"github", "tag", "files", "private" and "contact", names no GitHub repo, has no valid
"tag" or "files", or is not named after its repo.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_add_on import files_problem, is_email, is_tag, repo_from_string, slug   # noqa: E402

FIELDS = {"github", "tag", "files", "private", "contact"}
LISTED_FIELDS = ("github", "tag", "files", "private")   # what goes in manifest.json


def read_entries(folder):
    entries, problems = [], []
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(folder, name)
        try:
            with open(path, encoding="utf-8") as f:
                entry = json.load(f)
        except (OSError, ValueError) as error:
            problems.append(f"{path}: not valid JSON ({error})")
            continue
        if not isinstance(entry, dict):
            problems.append(f"{path}: not a JSON object")
            continue
        extra = set(entry) - FIELDS
        if extra:
            problems.append(f"{path}: unknown field(s) {', '.join(sorted(extra))}")
        named = repo_from_string(entry.get("github", "")) if isinstance(entry.get("github"), str) else None
        if not named:
            problems.append(f"{path}: \"github\" is not https://github.com/<owner>/<repo>")
            continue
        if entry["github"] != f"https://github.com/{named[0]}/{named[1]}":
            problems.append(f"{path}: write \"github\" as https://github.com/{named[0]}/{named[1]}")
        if name[:-5] != slug(*named):
            problems.append(f"{path}: name it {slug(*named)}.json")
        if "tag" not in entry:
            problems.append(f"{path}: \"tag\" is missing (the release tag the Add On was submitted with)")
        elif not is_tag(entry["tag"]):
            problems.append(f"{path}: \"tag\" is not a release tag")
        if "files" not in entry:
            problems.append(f"{path}: \"files\" is missing (the SHA-256 of each .lunaaddon the Add On was submitted with)")
        elif files_problem(entry["files"]):
            problems.append(f"{path}: {files_problem(entry['files'])}")
        if "private" in entry and not isinstance(entry["private"], bool):
            problems.append(f"{path}: \"private\" is not true or false")
        if "contact" in entry and not is_email(entry["contact"]):
            problems.append(f"{path}: \"contact\" is not an e-mail address")
        entries.append({k: entry[k] for k in LISTED_FIELDS if k in entry})
    return entries, problems


def main():
    args = sys.argv[1:]
    check_only = "--check" in args
    args = [a for a in args if a != "--check"]
    folder = args[0] if args else "add_ons"
    output = args[1] if len(args) > 1 else "manifest.json"

    entries, problems = read_entries(folder)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    if check_only:
        print(f"{len(entries)} entries OK")
        return 0
    with open(output, "w", encoding="utf-8") as f:
        json.dump({"add_ons": entries}, f, indent=4)
        f.write("\n")
    print(f"wrote {output} with {len(entries)} entries")
    return 0


if __name__ == "__main__":
    sys.exit(main())
