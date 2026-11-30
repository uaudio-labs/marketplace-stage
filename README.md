# LUNA Add On Marketplace

The list of GitHub repositories whose Add Ons LUNA shows in Settings > ADD ONS > MARKETPLACE.
LUNA reads [`manifest.json`](manifest.json) and lists every `.lunaaddon` attached to each
repository's latest release.

## Submitting an Add On

1. Make the repository public and publish a release (not a draft or pre-release) with your
   `.lunaaddon` attached.
2. In LUNA, choose **SUBMIT** in Settings > ADD ONS > MARKETPLACE and enter the repository's
   address. LUNA checks the release, then opens a submission issue here, already filled in.
   You can also [open one yourself](../../issues/new?template=submit-add-on.yml).
3. Enter a contact e-mail (the issue is public, so the address is too) and create the issue.
   LUNA fills the e-mail in when your `.lunaaddon`'s `manifest.json` gives one as `"contact"`,
   at its top level or on an Add On. You need a GitHub account. A check runs on the release and comments on
   the issue. If something is wrong, fix it and edit the issue to check it again. To submit a
   release other than the latest, enter its tag as **Release tag** (optional); leave it blank
   for the latest release. The tagged release must not be a draft or pre-release and must have
   exactly one `.lunaaddon` attached.
4. When the check passes, a branch adding your repository is pushed for review. Universal
   Audio reviews it; once it is merged, your Add On appears in LUNA and the issue closes.

The submission records the tag of the release that was checked. To list a new release of an
Add On that is already in the marketplace, publish the release and submit the repository again:
the check runs on the new release, and its branch updates the entry's tag (keeping its contact
unless you give a new one). A repository whose latest release (or the release whose tag you
enter) is the one already listed is refused. LUNA still lists each repository's latest release for now, so later releases also
appear without submitting again.

### What is checked

The contact e-mail is an e-mail address. The repository is public, its latest release (or the release whose tag the issue gives) is not the one already listed, and that release has at least one
`.lunaaddon`. Each `.lunaaddon` is a zip whose shallowest `manifest.json` (outside `__MACOSX`)
declares at least one Add On with `name`, `id`, exactly one of `html` and `url`, and `width` and
`height` when it opens in a window (the default `target`). The `html` and `icon` files it names
must be inside the `.lunaaddon`, and no two Add Ons in it may share an `id`. The issue's
**Rights** box must be ticked, confirming you made everything in the Add On or have permission
to share it. Nothing in the release is run.

The content checks then look for things a person should judge, and if they find any, the
submission waits for a maintainer's review instead of being listed automatically (it is not
refused):

- profanity or slurs in the repository's name or description, the release's name or notes, an
  Add On's name, or a text file in the `.lunaaddon`;
- another company's brand or product name (Pro Tools, SSL, 1176, …) in the repository's or an
  Add On's name, which can suggest an endorsement;
- audio, video, MIDI or sample files in the `.lunaaddon`, or audio or video embedded in its
  code, which may be someone else's recordings;
- notices marking content as confidential or not for distribution.

Run the same check locally:

```bash
python3 scripts/check_add_on.py https://github.com/<owner>/<repo> [--tag <tag>]
```

## For maintainers

- Each listed repository is one file, `add_ons/<owner>.<repo>.json` (lower case), holding
  `{ "github": "https://github.com/<owner>/<repo>", "tag": "<release tag>" }`, plus
  `"private": true` for a repository only developers signed in to the GitHub CLI can read. A submitted entry also holds
  `"contact": "<e-mail>"`, the address from the submission issue, so maintainers know whom to
  ask about the Add On; it is left out of `manifest.json`. A submission that named a release tag
  also holds `"release": { "tag": "<tag>", "asset": "<file>.lunaaddon", "sha256": "<hex>" }`: the
  release's one `.lunaaddon` and its GitHub digest. It is optional, and copied into
  `manifest.json`. `"tag"` is required: it is the tag
  of the release `scripts/check_add_on.py` checked, and it is copied into `manifest.json`. One
  file per entry means submission pull requests never conflict.
- `manifest.json` is generated: the **Build manifest** workflow rebuilds it from `add_ons/` on
  every push to `main` (`python3 scripts/build_manifest.py`). Don't edit it by hand.
- The **Submit Add On** workflow handles issues labelled `add-on-submission` (the issue form adds
  it): it runs `scripts/check_add_on.py`, then `scripts/push_submission.sh` creates
  `submit/<owner>-<repo>` from `main` with the entry (for a repository already listed, the
  entry with the new tag, keeping `"private"` and, unless the issue gives a new one, `"contact"`), in a commit whose message closes the issue
  once it reaches `main`, and comments a link that opens the pull request, already filled in.
  The workflow cannot create the pull request itself: the `uaudio-labs` organization does not
  let GitHub Actions create pull requests. Editing the issue checks it again and updates the
  same branch (and its pull request, once open).
- To accept a submission, follow the link in the issue's comment to create the pull request,
  review the Add On, and merge. To decline, close the issue with a comment and delete its
  `submit/` branch.
- A submission the content checks flagged gets its pull request but is not merged: it opens
  as a draft labelled `needs-review`, and the issue's comment lists what was found (profanity is
  masked). To approve it, review the Add On, mark the pull request ready for review and merge
  it. To decline, close the pull request and the issue. While an open or declined pull request
  from the branch has the label, editing the issue updates the pull request but never merges
  it, so a declined repository is always reviewed by hand; one you merged is not held again.
- The content checks' word lists are `scripts/rules/blocked_words.txt` (profanity and slurs)
  and `scripts/rules/trademarks.txt` (other companies' names). Change them in a pull request;
  the **Build manifest** check runs `tests/` on every pull request.
- To remove an Add On, delete its file from `add_ons/`, or use a takedown request.
- The **Submit Take Down** workflow handles issues labelled `add-on-takedown` (opened with
  [the takedown form](../../issues/new?template=submit-take-down.yml)): it runs
  `scripts/check_takedown.py`, which checks the repository is listed, then
  `scripts/push_takedown.sh` creates `takedown/<owner>-<repo>` from `main` deleting the entry,
  in a commit that closes the issue once it reaches `main`, and comments a link that opens the
  pull request. The comment notes when the repository's owner opened the request. To decline,
  close the issue with a comment and delete its `takedown/` branch.
