# Proposal: separate the marketplace code from its configuration

Ticket: SUB-219 · Author: Shawn Grona · Status: code written, not committed or tested on GitHub

## ▶ Next steps

The code is written in all three repos on branch `SUB-219`, in local working trees only
(`~/Documents/uaudio-cloud/marketplace-tools`, `marketplace-stage`, `marketplace`). Nothing
is committed or pushed. Do these in order:

### 1. Before anything can run

- [ ] **IT makes `uaudio-labs/marketplace-tools` public.** It is internal, and public repos
      can't call workflows in an internal repo, so every stage workflow fails until then.
- [ ] Review the changes in all three repos (`git status`, `git diff` in each).
- [ ] In `marketplace-tools`: `python3 -I -m unittest discover -s tests` (72 tests pass).

### 2. Push `marketplace-tools`

- [ ] Commit and push `SUB-219` in `marketplace-tools`. Don't merge it yet: stage's callers
      point at this branch (`@SUB-219`) while you test.
- [ ] Open its pull request and check that `CI` passes. Its `registries` job checks both
      marketplace repos' `add_ons/`; prod and stage have no `marketplace.config.json` on
      `main` yet, so it runs without one until they do.
- [ ] Turn on branch protection on `main` in `marketplace-tools`, requiring `CI`.

### 3. Wire up and test stage

Issue workflows run from `main`, so stage's PR has to be merged before it can be tested.

- [ ] Commit and push `SUB-219` in `marketplace-stage`, open its pull request, and merge it.
- [ ] **Change the required status check** on `marketplace-stage`'s `main` from `check` to
      `manifest / check` (Settings → Branches). It's renamed because the job now runs inside a
      called workflow. Without this, pull requests wait forever for the old name.
- [ ] Check that stage has the secrets `PUBLISHER_APP_ID` and `PUBLISHER_APP_KEY`.
- [ ] Test on stage:
  - [ ] A clean submission: the check comments, a `submit/` branch is pushed and a pull
        request is opened (not merged).
  - [ ] A submission the content checks flag: a draft pull request labelled `needs-review`.
  - [ ] An update: a repo already listed, with a new release.
  - [ ] A submission from Universe (stage's App, `5839818` / bot `358915749`): no contact
        e-mail or Rights box needed.
  - [ ] A takedown request.
  - [ ] Merging a submission rebuilds `manifest.json` on `main`.
  - [ ] **Audit latest releases**, run by hand from the Actions tab. Expect an issue
        labelled `latest-release-audit`: a local run found 5 problems in stage's listings,
        which never had the audit before.
  - [ ] Set the variable `MARKETPLACE_TOOLS_REF` to a test branch of `marketplace-tools`,
        check a run uses it, then delete the variable.

### 4. Release `v1.0.0`

- [ ] Merge `marketplace-tools`' pull request and tag `main`:
      `git tag v1.0.0 && git push origin v1.0.0`.
- [ ] In `marketplace-stage`, change every `SUB-219` in `.github/workflows/` to `v1.0.0`
      (both the `@SUB-219` and the `'SUB-219'` default), in a pull request. Merge it and
      check one run.

### 5. Production

Only after `v1.0.0` exists: prod's callers already pin it, and fail without it.

- [ ] Commit and push `SUB-219` in `marketplace`, open its pull request, and merge it.
- [ ] Change the required status check on `marketplace`'s `main` from `check` to
      `manifest / check`.
- [ ] Check one real run of each workflow, and run **Audit latest releases** by hand.

### Things to know

- The publish job now has `contents: read` instead of `permissions: {}`, so it can check out
  `marketplace-tools`. Its write access still comes only from the App's token.
- `.github/workflows/audit-latest-releases.yml` in prod shows as modified: it's now a caller.
- `PROPOSAL.md` is in `marketplace-stage` only. Delete it or move it to `marketplace-tools`
  before merging stage, if you don't want it there.

## Problem

[`uaudio-labs/marketplace-stage`](https://github.com/uaudio-labs/marketplace-stage) and
[`uaudio-labs/marketplace`](https://github.com/uaudio-labs/marketplace) run the same GitHub
workflow for two LUNA environments. Each repo holds a full copy of the code (`.github/`,
`scripts/`, `tests/`) next to its own data (`add_ons/`, `manifest.json`). The copies are kept
in step by hand, and stage's copy has fallen behind prod's.

The environments should behave exactly the same. The only things that differ are:

| | stage | prod |
|---|---|---|
| `UNIVERSE_APP_ID` (the `ua-universe-marketplace` App) | `5839818` | `5545873` |
| `UNIVERSE_BOT_ID` (its bot user) | `358915749` | `350430415` |
| Secrets `PUBLISHER_APP_ID`, `PUBLISHER_APP_KEY` | stage's values | prod's values |
| `add_ons/`, `manifest.json` | stage's listings | prod's listings |

## Decisions

- **The code lives in [`uaudio-labs/marketplace-tools`](https://github.com/uaudio-labs/marketplace-tools)**,
  and the two marketplace repos keep only their data and settings.
- **Prod's code is the source.** `marketplace-tools` starts from `marketplace`'s `scripts/`,
  `tests/` and workflows as they are. Stage's copy is out of date and is thrown away.
- **`marketplace-tools` is public**, because GitHub doesn't let public repos use workflows or
  actions from an internal or private one. The code is public in both marketplace repos
  already, and the submitter guide tells outside developers to run the checker themselves.
  *(Waiting on IT: the repo was created as internal.)*
- **Both repos pin a release tag** of `marketplace-tools` (e.g. `@v1.0.0`). A new version goes
  to stage first and then to prod, each as a pull request.
- **Stage can run a branch of `marketplace-tools`** for testing, through a repo variable,
  without any commits (see [Testing a branch on stage](#testing-a-branch-on-stage)).

## Layout

### `marketplace-tools`

```
marketplace-tools/
├── .github/workflows/
│   ├── build-manifest.yml          # on: workflow_call
│   ├── submit-add-on.yml           # on: workflow_call
│   ├── submit-take-down.yml        # on: workflow_call
│   ├── audit-latest-releases.yml   # on: workflow_call
│   └── ci.yml                      # runs tests/ on this repo's pull requests
├── scripts/                        # from marketplace, plus the publish job's bash as a script
│   └── rules/
├── tests/
└── README.md                       # maintainer documentation
```

Inside a reusable workflow, `actions/checkout` checks out the *calling* repo. So each shared
workflow checks out the calling repo (its `add_ons/` and `marketplace.config.json`), then
checks out `marketplace-tools` into a subfolder at the `tools-ref` input and runs the scripts
from there.

### Each marketplace repo

```
marketplace-stage/  (and marketplace/)
├── .github/
│   ├── ISSUE_TEMPLATE/       # GitHub only reads these from the repo itself
│   └── workflows/            # one short caller per workflow, the same in both repos
├── add_ons/
├── manifest.json
├── marketplace.config.json
└── README.md                 # how to submit, for Add On developers
```

`marketplace.config.json` holds the settings that used to be constants in `check_add_on.py`:

```json
{
    "universe_app_id": 5839818,
    "universe_bot_id": 358915749
}
```

A caller looks like this. GitHub only starts workflows from a repo's own `.github/`, so the
triggers have to stay here:

```yaml
name: Submit Add On
on:
  issues:
    types: [opened, edited, reopened]
permissions:
  contents: write
  pull-requests: read
  issues: write
jobs:
  submit:
    uses: uaudio-labs/marketplace-tools/.github/workflows/submit-add-on.yml@v1.0.0
    with:
      tools-ref: ${{ vars.MARKETPLACE_TOOLS_REF || 'v1.0.0' }}
    secrets: inherit   # PUBLISHER_APP_ID, PUBLISHER_APP_KEY stay per repo
```

The `push` trigger in `build-manifest.yml` watches `add_ons/**`, `marketplace.config.json` and
`.github/workflows/**`, so moving to a new version also rebuilds `manifest.json`. The
marketplace repos' pull request check runs `build_manifest.py --check`. The unit tests run in
`marketplace-tools`.

## Releasing a new version

1. Merge the change in `marketplace-tools` and tag it (`v1.1.0`).
2. Open a pull request in `marketplace-stage` that changes both `@v1.0.0` and the
   `'v1.0.0'` default in its callers to `v1.1.0`. Merge it and test.
3. Open the same pull request in `marketplace`.

## Testing a branch on stage

`uses: …@ref` must be written out literally, and issue-triggered workflows always run from
`main`, so stage can't run a branch of `marketplace-tools` just by pushing one. Instead:

1. Push the branch to `marketplace-tools`.
2. In `marketplace-stage`, set the repo variable `MARKETPLACE_TOOLS_REF` to the branch name
   (Settings → Secrets and variables → Actions → Variables).
3. Open or edit a submission issue on stage. The workflows run the branch's `scripts/`.
4. Delete the variable when you're done. Prod never sets it.

This covers everything in `scripts/`. To keep that "everything", the publish job's inline
bash moves into `scripts/` too. A change to the reusable workflow YAML itself (steps,
permissions, triggers) can only be tested by editing the `@ref` in stage's callers on `main`,
then putting it back.

## What was changed (on `SUB-219`)

- **`marketplace-tools`:** prod's `scripts/`, `scripts/rules/` and `tests/` as they were,
  except: `check_add_on.py` reads the Universe App and bot ids from `--config
  marketplace.config.json` (required with `--event`) instead of constants;
  `build_manifest.py --check --config` validates that file; the publish job's bash is now
  `scripts/open_pull_request.sh`; 3 new tests. Added the four reusable workflows, `ci.yml`,
  `.gitignore`, and the maintainer README.
- **`marketplace-stage`:** deleted `scripts/` and `tests/`; the four workflows are callers
  pinned to `marketplace-tools@SUB-219`; added `marketplace.config.json` (`5839818` /
  `358915749`); README is prod's submitter guide plus a maintainer pointer.
- **`marketplace`:** the same as stage, pinned to `v1.0.0`, with prod's ids (`5545873` /
  `350430415`).
