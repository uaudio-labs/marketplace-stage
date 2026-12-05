# LUNA Add On Marketplace

> This is the **stage** marketplace. The production one is [uaudio-labs/marketplace](https://github.com/uaudio-labs/marketplace).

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
   the issue. If something is wrong, fix it and edit the issue to check it again.
4. When the check passes, a branch adding your repository is pushed for review. Universal
   Audio reviews it; once it is merged, your Add On appears in LUNA and the issue closes.

The submission records the tag of the release that was checked and the SHA-256 of each of its
`.lunaaddon` files, so replacing a file in a release after it was checked is noticed. Don't
change a listed release's files: publish a new release instead. To list a new release of an
Add On that is already in the marketplace, publish the release and submit the repository again:
the check runs on the new release, and its branch updates the entry's tag and files (keeping
its contact unless you give a new one). A repository whose latest release is the one already listed is
refused. LUNA still lists each repository's latest release for now, so later releases also
appear without submitting again.

### What is checked

The contact e-mail is an e-mail address. The repository is public, its latest release is not the one already listed, and that release has at least one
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
- another company's brand or product name (Pro Tools, SSL, 1176, Claude, Stable Audio, …) in the
  repository's or an Add On's name, which can suggest an endorsement, including one glued into a
  word (`ClaudeMix`, `LunaGPT`);
- another company's service or hardware used in a way its terms may not allow (see
  [Third-party terms](#third-party-terms));
- a server in the manifest's `network` list that hasn't been reviewed, or whose terms need a
  look for every Add On that uses it (`scripts/rules/network_hosts.txt`);
- audio, video, MIDI or sample files in the `.lunaaddon`, or audio or video embedded in its
  code, which may be someone else's recordings;
- notices marking content as confidential or not for distribution.

## Third-party terms

An Add On must follow the terms of every service and device it uses, not only UA's. The check
holds a submission for a maintainer when it finds:

- signing users in with their consumer AI plan where that company doesn't allow it. Anthropic
  doesn't let third-party apps offer Claude.ai login or route requests through a user's Claude
  plan, and Google doesn't let other software use Gemini CLI's service: use an API key. OpenAI
  (Sign in with ChatGPT) and GitHub (the Copilot SDK) do let an app use the user's plan, through
  their official programs with the app's own client id, so those are held to confirm that's
  how it's done;
- a service's private or undocumented API, downloading from a streaming service, or a service
  whose terms restrict this kind of use (Freesound, Spotify, SoundCloud, Splice, Suno, …), or
  content under a non-commercial licence (CC BY-NC), which can't be used in a commercial setting;
- an API key written into the code. A key must be the user's own: a builder's key ships to every
  user, which OpenAI's key safety guidance says never to do in a client-side app. The comment
  names the file, never the key;
- driving another company's hardware directly (over USB, HID, serial, Bluetooth or SysEx; the
  comment names the maker from the ids used), reverse engineering, or getting around a licence
  check or copy protection.

It looks in the `.lunaaddon`'s text files, the release's source code (where a helper app that
runs outside LUNA lives), the repository's description and the release's name and notes. With
any finding, the comment also lists the other companies the Add On names, and links the terms
each reason is based on with the date someone last checked them. A use the text denies ("you
may not reverse-engineer it") or says was removed (a changelog's "Removed:") doesn't count.

**Bring your own key isn't automatically safe.** Letting each user paste their own API key is
often the right pattern (Anthropic allows it), but not always. Freesound's API terms make
commercial use a licence negotiated with UPF, one key per application, and Freesound told UA by
email that an Add On in LUNA counts as commercial use and should ship with UA's key, not each
user's. Google makes its Gemini API, and Groq its services, for business use, not consumers.
Where a service's terms don't say whether an app may take a user's own key (OpenAI's and
Stability's don't), its host is `ok` when the Add On sends the key only to that service from the
user's computer, with no server of the builder's in between. LUNA only lets an Add On's page
reach the servers in its manifest, so that can be seen there; a helper app outside LUNA isn't
limited that way, so a maintainer checks what it sends where. Check the service's terms for an
Add On that takes the user's own key before listing it.

Run the same check locally with [marketplace-tools](https://github.com/uaudio-labs/marketplace-tools):

```bash
git clone https://github.com/uaudio-labs/marketplace-tools
python3 marketplace-tools/scripts/check_add_on.py https://github.com/<owner>/<repo>
```

## For maintainers

This repository holds only the marketplace's data and settings:

- `add_ons/` — one file per listed repository, `add_ons/<owner>.<repo>.json`. Remove an Add On
  by deleting its file, or with a takedown request.
- `manifest.json` — generated from `add_ons/` on every push to `main`. Don't edit it by hand.
- `marketplace.config.json` — this environment's UA Universe Marketplace App.
- `.github/ISSUE_TEMPLATE/` — the submission and takedown forms.
- `.github/workflows/` — short workflows that call the reusable ones in
  [uaudio-labs/marketplace-tools](https://github.com/uaudio-labs/marketplace-tools) at a pinned
  tag. They are the same in every environment.

The checks, the workflows' steps, how to release a new version and how to test a branch of
`marketplace-tools` on stage are all described in
[its README](https://github.com/uaudio-labs/marketplace-tools#readme).
