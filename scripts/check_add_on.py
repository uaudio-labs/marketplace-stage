#!/usr/bin/env python3
"""Checks that a GitHub repo can be listed in the LUNA Add On Marketplace.

The repo must be public, and its latest release (or the release with the tag asked
for) must have at least one .lunaaddon attached. Each .lunaaddon must be a zip holding a manifest.json that LUNA reads as
at least one Add On, with the files the manifest names ("html", "icon") inside it.
The rules follow LUNA's (Rack_AddOn::FromVar() and Rack_AddOnMarketplace in
hbsystem): the manifest is the shallowest manifest.json outside __MACOSX, and each
Add On needs "name" (or the older "title"), "id", exactly one of "html" and "url",
and, when it opens in a window (the default "target"), "width" and "height".

Nothing in the release is run: each .lunaaddon is downloaded and its zip directory
and manifest are read. The entry records the checked release's tag as "tag". When a
tag was asked for, the release must have exactly one .lunaaddon, with a GitHub
"digest" its download matches, and the entry also records
"release": {"tag", "asset" (the file's name), "sha256" (the digest's hex)}.

Usage:
    check_add_on.py https://github.com/<owner>/<repo> [--tag <tag>] [--contact <e-mail>]
    check_add_on.py --event "$GITHUB_EVENT_PATH" --registry add_ons --json result.json

With --event, the repo, the release tag and the submitter's contact e-mail are read
from the "GitHub repository", "Release tag" and "Contact e-mail" fields of the issue
form (.github/ISSUE_TEMPLATE/submit-add-on.yml) in the issue event. A blank tag
checks the latest release (not a draft or pre-release); a tag checks that release,
which must not be a draft or pre-release either. The e-mail is required then, and goes in the entry as "contact". An issue the UA Universe
Marketplace App opened for a builder (universe.uaudio.com's Publish) needs no
e-mail and puts none in the public entry: Universe already knows who they are. With
--registry, a repo already listed there is refused, unless the issue names a release
tag other than the listed one: the entry then replaces the listed one (keeping its
contact when the issue gives none). With --json, the result is
written for the workflow; the exit status is then 0 whether or not the repo
passed, and 1 only when the check itself could not run.

GITHUB_TOKEN, when set, is sent to api.github.com only (never with a download).
"""

import argparse
import hashlib
import json
import os
import posixpath
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile

API = "https://api.github.com"
FORM_FIELD = "GitHub repository"     # the label of the form's add_on_repository input
CONTACT_FIELD = "Contact e-mail"     # the label of the form's contact_email input
TAG_FIELD = "Release tag"            # the label of the form's release_tag input
MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024
MAX_MANIFEST_BYTES = 1024 * 1024     # as LUNA's kMaxManifestBytes
USER_AGENT = "uaudio-labs-marketplace-check"

# GitHub's own limits on owner and repo names; "." and ".." are refused separately.
OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
# The private "UA Universe Marketplace" GitHub App (uaudio/universe-hub, backend/publish.py). GitHub sets an
# issue's performed_via_github_app itself, so nobody else can claim it.
UNIVERSE_APP_ID = 5545873
# A release tag as git allows it in a ref name, without whitespace or control characters.
# GitHub's "digest" of a release asset.
DIGEST_RE = re.compile(r"^sha256:([0-9a-f]{64})$")
TAG_RE = re.compile(r"^(?!.*\.\.)(?!.*@\{)(?![./-])[^\x00-\x20\x7f~^:?*\[\\]{1,255}(?<![./])(?<!\.lock)$")
# A plain address: no spaces, quotes, brackets or markdown, and a dotted domain.
EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+$")


def is_email(text):
    return isinstance(text, str) and len(text) <= 254 and bool(EMAIL_RE.match(text))


def is_tag(text):
    return isinstance(text, str) and bool(TAG_RE.match(text))


def repo_from_string(text):
    """(owner, repo) a pasted URL names, as LUNA's RepoURLFromString() reads it: the
    scheme and "www." are optional, and a trailing "/" or ".git", a query or fragment,
    and a path into the repo are dropped. None for anything else."""
    text = (text or "").strip()
    text = re.split(r"[?#]", text, maxsplit=1)[0]
    text = re.sub(r"^https?://", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^www\.", "", text, flags=re.IGNORECASE)
    parts = text.split("/")
    if len(parts) < 3 or parts[0].lower() != "github.com":
        return None
    owner, repo = parts[1], parts[2]
    if repo.lower().endswith(".git"):
        repo = repo[:-4]
    if not OWNER_RE.match(owner) or not REPO_RE.match(repo) or repo in (".", ".."):
        return None
    return owner, repo


def slug(owner, repo):
    """The registry's name for a repo: add_ons/<slug>.json, branch submit/<owner>-<repo>."""
    return f"{owner}.{repo}".lower()


def field_from_issue(event_path, label):
    """The text of the form field with this label in an issues event, or None."""
    with open(event_path, encoding="utf-8") as f:
        event = json.load(f)
    body = (event.get("issue") or {}).get("body") or ""
    # A form issue's body is "### <label>\n\n<value>\n\n### <next label>...".
    match = re.search(r"^###\s+" + re.escape(label) + r"\s*$(.*?)(?=^###\s|\Z)", body, re.MULTILINE | re.DOTALL)
    if not match:
        return None
    value = match.group(1).strip()
    return None if value in ("", "_No response_") else value


def opened_by_universe(event_path):
    """True when the UA Universe Marketplace App opened the issue for a builder."""
    with open(event_path, encoding="utf-8") as f:
        event = json.load(f)
    app = (event.get("issue") or {}).get("performed_via_github_app") or {}
    return app.get("id") == UNIVERSE_APP_ID


def repo_from_issue(event_path):
    """The text of the form's repo field in an issues event, or None."""
    return field_from_issue(event_path, FORM_FIELD)


def listed_repos(registry):
    """The entry of every repo the registry folder lists, by lower-case owner.repo
    ({} for an entry that cannot be read)."""
    listed = {}
    if not registry or not os.path.isdir(registry):
        return listed
    for name in os.listdir(registry):
        if not name.endswith(".json"):
            continue
        listed[name[:-5].lower()] = {}
        try:
            with open(os.path.join(registry, name), encoding="utf-8") as f:
                entry = json.load(f)
            listed[name[:-5].lower()] = entry if isinstance(entry, dict) else {}
            named = repo_from_string(entry.get("github", ""))
            if named:
                listed[slug(*named)] = entry
        except (OSError, ValueError, AttributeError):
            pass    # build_manifest.py reports a bad entry
    return listed


def api_get(path):
    request = urllib.request.Request(API + path, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    })
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        # Not forwarded if GitHub redirects elsewhere.
        request.add_unredirected_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, None


def download(url, path):
    """Downloads a public release asset, without any token. Its sha256 (hex), or None
    when it is larger than MAX_DOWNLOAD_BYTES."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    total = 0
    sha256 = hashlib.sha256()
    with urllib.request.urlopen(request, timeout=120) as response, open(path, "wb") as out:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                return sha256.hexdigest()
            total += len(chunk)
            if total > MAX_DOWNLOAD_BYTES:
                return None
            out.write(chunk)
            sha256.update(chunk)


def find_manifest(names):
    """The shallowest manifest.json outside __MACOSX, as LUNA's installer finds it."""
    candidates = [n for n in names
                  if posixpath.basename(n) == "manifest.json" and not n.startswith("__MACOSX/") and "/__MACOSX/" not in n]
    if not candidates:
        return None
    return min(candidates, key=lambda n: (n.count("/"), n))


def zip_path(manifest_path, relative):
    """Where a file the manifest names is in the zip, or None for an absolute path or
    one that leaves the zip (as LUNA's ZipPathFromManifest())."""
    relative = re.split(r"[?#]", relative, maxsplit=1)[0]
    if not relative or relative.startswith("/") or re.match(r"^[A-Za-z]:", relative):
        return None
    joined = posixpath.normpath(posixpath.join(posixpath.dirname(manifest_path), relative))
    if joined == ".." or joined.startswith("../"):
        return None
    return joined


def check_entry(entry, defaults, manifest_path, names, where, problems):
    """One Add On of a manifest, as Rack_AddOn::AddEntry() reads it. Its summary, or None."""
    if not isinstance(entry, dict):
        problems.append(f"{where} is not an object.")
        return None
    name_field = "name" if "name" in entry else "title"
    missing = [f for f in (name_field, "id") if f not in entry]
    target = entry.get("target", "window")
    if target not in ("browser", "app", "page", "editor"):
        target = "window"
    if target == "window":
        missing += [f for f in ("width", "height") if f not in entry]
    if missing:
        problems.append(f"{where} is missing {', '.join(repr(f) for f in missing)}.")
        return None
    if ("html" in entry) == ("url" in entry):
        problems.append(f"{where} needs exactly one of \"html\" and \"url\".")
        return None
    for field in ("html", "icon"):
        value = entry.get(field)
        if value is None:
            continue
        if not isinstance(value, str):
            problems.append(f"{where}: \"{field}\" is not a string.")
            continue
        path = zip_path(manifest_path, value)
        if path is None:
            problems.append(f"{where}: \"{field}\" ({value}) must be a path inside the Add On.")
        elif path not in names:
            problems.append(f"{where}: \"{field}\" names {value}, which is not in the .lunaaddon.")
    return {
        "id": str(entry["id"]),
        "name": str(entry[name_field]),
        "version": str(entry.get("version", "")),
        "manufacturer": str(entry.get("manufacturer", defaults.get("manufacturer", ""))),
        "target": target,
    }


def check_file(path, file_name, problems):
    """One .lunaaddon. Its Add Ons' summaries."""
    try:
        with zipfile.ZipFile(path) as archive:
            infos = {info.filename: info for info in archive.infolist()}
            manifest_path = find_manifest(infos)
            if manifest_path is None:
                problems.append(f"{file_name} has no manifest.json.")
                return []
            if infos[manifest_path].file_size > MAX_MANIFEST_BYTES:
                problems.append(f"{file_name}: its manifest.json is larger than 1 MB.")
                return []
            text = archive.read(manifest_path).decode("utf-8-sig")
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, UnicodeDecodeError) as error:
        problems.append(f"{file_name} could not be read as a zip with a UTF-8 manifest.json ({error}).")
        return []
    try:
        manifest = json.loads(text)
    except ValueError as error:
        problems.append(f"{file_name}: its manifest.json is not valid JSON ({error}).")
        return []
    if not isinstance(manifest, dict):
        problems.append(f"{file_name}: its manifest.json is not a JSON object.")
        return []

    names = set(infos)
    add_ons = []
    if "add_ons" in manifest:
        entries = manifest["add_ons"]
        if not isinstance(entries, list) or not entries:
            problems.append(f"{file_name}: \"add_ons\" in its manifest.json is not a list of Add Ons.")
            return []
        defaults = {"manufacturer": manifest.get("manufacturer", "")} if isinstance(manifest.get("manufacturer"), str) else {}
        for index, entry in enumerate(entries):
            summary = check_entry(entry, defaults, manifest_path, names, f"{file_name}: Add On {index + 1}", problems)
            if summary:
                add_ons.append(summary)
    else:
        summary = check_entry(manifest, {}, manifest_path, names, f"{file_name}: the manifest's Add On", problems)
        if summary:
            add_ons.append(summary)
    ids = [a["id"].lower() for a in add_ons]
    if len(set(ids)) != len(ids):
        problems.append(f"{file_name}: two Add Ons have the same \"id\".")
    return add_ons


def check(text, registry=None, contact=None, contact_required=False, tag=None):
    """The result for a submitted repo URL: ok, problems, and what the workflow needs.
    With a tag, the release with that tag is checked instead of the latest one."""
    result = {"ok": False, "input": text or "", "problems": [], "files": []}
    problems = result["problems"]
    if tag is not None:
        result["requested_tag"] = tag
        if not is_tag(tag):
            problems.append(f"The release tag ({tag!r}) is not a tag name the marketplace can list.")
            return result
    if contact is None and contact_required:
        problems.append("Enter a contact e-mail.")
    elif contact is not None and not is_email(contact):
        problems.append("The contact e-mail is not an e-mail address. Enter it as name@example.com.")
    named = repo_from_string(text)
    if not named:
        problems.append("This is not the address of a GitHub repository. Enter it as https://github.com/owner/repository.")
        return result

    status, info = api_get(f"/repos/{named[0]}/{named[1]}")
    if status != 200 or not info:
        problems.append(f"github.com/{named[0]}/{named[1]} was not found. Check the address and that the repository is public.")
        return result
    if info.get("private") or info.get("visibility", "public") != "public":   # private or internal
        problems.append("The repository is not public. The marketplace only lists public repositories.")
        return result
    owner, repo = info["full_name"].split("/", 1)   # GitHub's own spelling
    result.update({
        "full_name": info["full_name"],
        "url": f"https://github.com/{owner}/{repo}",
        "slug": slug(owner, repo),
        "branch": f"submit/{owner}-{repo}".lower(),
        "entry": {"github": f"https://github.com/{owner}/{repo}"},
    })
    if is_email(contact):
        result["entry"]["contact"] = contact
    listed = listed_repos(registry).get(result["slug"])
    if listed is not None:
        listed_tag = listed.get("tag")
        if tag is None:
            problems.append(f"{info['full_name']} is already in the marketplace. A new release is listed without submitting it again.")
            return result
        if tag == listed_tag:
            problems.append(f"{info['full_name']} is already in the marketplace at {tag}. Enter the tag of another release to update it.")
            return result
        # A release other than the listed one: the entry replaces the listed one.
        result["update"] = listed_tag if isinstance(listed_tag, str) else ""
        if "contact" not in result["entry"] and is_email(listed.get("contact")):
            result["entry"]["contact"] = listed["contact"]
    if info.get("archived"):
        problems.append("The repository is archived.")

    if tag is None:
        which = "The latest release"
        status, release = api_get(f"/repos/{owner}/{repo}/releases/latest")
        if status != 200 or not release:
            problems.append("The repository has no published release. Publish a release (not a draft or pre-release) with a .lunaaddon attached.")
            return result
    else:
        which = f"The release {tag}"
        status, release = api_get(f"/repos/{owner}/{repo}/releases/tags/{urllib.parse.quote(tag, safe='')}")
        if status != 200 or not release:
            problems.append(f"The repository has no published release with the tag {tag}. Check the tag, or leave it blank to submit the latest release.")
            return result
        if release.get("draft") or release.get("prerelease"):
            problems.append(f"{which} is a draft or pre-release. Publish it as a full release, or submit another one.")
            return result
    result["tag"] = release.get("tag_name", "")
    if not is_tag(result["tag"]):
        problems.append(f"{which}'s tag ({result['tag']!r}) is not a tag name the marketplace can list.")
        return result
    # The release checked here is the one the entry records; submit again for a new one.
    entry = result["entry"]
    result["entry"] = {"github": entry.pop("github"), "tag": result["tag"], **entry}
    assets = [a for a in release.get("assets", []) if a.get("name", "").lower().endswith(".lunaaddon")]
    if not assets:
        problems.append(f"{which} ({result['tag']}) has no .lunaaddon file attached.")
        return result
    if tag is not None:
        # The entry pins one file by its digest, which LUNA checks before installing it.
        if len(assets) != 1:
            problems.append(f"{which} has {len(assets)} .lunaaddon files attached. A release submitted by its tag must have exactly one.")
            return result
        digest = DIGEST_RE.match(assets[0].get("digest") or "")
        if not digest:
            problems.append(f"GitHub has no sha256 digest for {assets[0]['name']}. Upload it to the release again.")
            return result
        result["entry"] = {"github": result["entry"]["github"], "tag": result["tag"],
                           "release": {"tag": result["tag"], "asset": assets[0]["name"], "sha256": digest.group(1)},
                           **{k: v for k, v in result["entry"].items() if k not in ("github", "tag")}}

    with tempfile.TemporaryDirectory() as folder:
        for index, asset in enumerate(assets):
            file_name = asset["name"]
            if asset.get("size", 0) > MAX_DOWNLOAD_BYTES:
                problems.append(f"{file_name} is larger than {MAX_DOWNLOAD_BYTES // (1024 * 1024)} MB.")
                continue
            path = os.path.join(folder, f"{index}.zip")
            try:
                sha256 = download(asset["browser_download_url"], path)
                if sha256 is None:
                    problems.append(f"{file_name} is larger than {MAX_DOWNLOAD_BYTES // (1024 * 1024)} MB.")
                    continue
                pinned = result["entry"].get("release")
                if pinned and sha256 != pinned["sha256"]:
                    problems.append(f"{file_name} does not match its GitHub digest.")
                    continue
            except (urllib.error.URLError, OSError) as error:
                problems.append(f"{file_name} could not be downloaded ({error}).")
                continue
            add_ons = check_file(path, file_name, problems)
            result["files"].append({"name": file_name, "add_ons": add_ons})

    result["ok"] = not problems
    return result


def markdown(result):
    """The result as an issue comment, without the pull request's link."""
    lines = []
    if result["ok"]:
        lines.append(f"✅ **{result['full_name']}** ({result.get('tag', '')}) passed the marketplace checks.")
    else:
        what = result.get("full_name") or result["input"] or "The submission"
        lines.append(f"❌ **{what}** cannot be added to the marketplace yet:")
        lines.append("")
        lines += [f"- {p}" for p in result["problems"]]
        lines.append("")
        release = "the release" if result.get("requested_tag") else "its latest release"
        lines.append(f"Fix the repository or {release}, then edit this issue (any change) to check it again.")
    if is_tag(result.get("requested_tag")) and "`" not in result["requested_tag"]:
        # After the first line, which Universe's submissions.parse_check reads for the version.
        lines[1:1] = ["", f"Tag `{result['requested_tag']}`"]
        if result["ok"] and result.get("update") and "`" not in result["update"]:
            lines[3:3] = ["", f"Updates the listed release `{result['update']}`."]
    for file in result["files"]:
        if not file["add_ons"]:
            continue
        lines.append("")
        lines.append(f"`{file['name']}`:")
        lines.append("")
        lines.append("| Name | ID | Version | Manufacturer |")
        lines.append("| --- | --- | --- | --- |")
        for a in file["add_ons"]:
            cells = [a["name"], f"`{a['id']}`", a["version"], a["manufacturer"]]
            lines.append("| " + " | ".join(c.replace("|", "\\|").replace("\n", " ") for c in cells) + " |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("repo", nargs="?", help="https://github.com/<owner>/<repo>")
    parser.add_argument("--event", help="an issues event (GITHUB_EVENT_PATH) to read the repo from")
    parser.add_argument("--tag", help="the release to check, instead of the latest (read from the issue with --event)")
    parser.add_argument("--contact", help="the submitter's e-mail, for the entry (read from the issue with --event)")
    parser.add_argument("--registry", help="the add_ons folder, to refuse a repo already listed")
    parser.add_argument("--json", help="write the result here")
    args = parser.parse_args()
    if bool(args.repo) == bool(args.event):
        parser.error("give a repo URL or --event")

    if args.event and (args.contact or args.tag):
        parser.error("--contact and --tag are read from the issue with --event")
    text = repo_from_issue(args.event) if args.event else args.repo
    universe = bool(args.event) and opened_by_universe(args.event)
    contact = None if universe else field_from_issue(args.event, CONTACT_FIELD) if args.event else args.contact
    tag = field_from_issue(args.event, TAG_FIELD) if args.event else args.tag
    result = check(text, args.registry, contact, contact_required=bool(args.event) and not universe, tag=tag)
    result["comment"] = markdown(result)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
        return 0
    print(result["comment"])
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
