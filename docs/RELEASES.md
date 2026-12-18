# Releases

People get a new version only when a release is published; ordinary pushes don't reach them.
The steps are checked by the tools: `release.py --publish` refuses until each one is done, and GitHub publishes only
after its own tests pass.

## Once, in the clone you release from

```
git clone https://github.com/enpuyou/thb-confocal-process.git && cd thb-confocal-process
uv sync --group dev
git config core.hooksPath .githooks          # tests before each push (a commit runs only the test files it stages)
ln -s /path/to/your/sample_image sample_image     # the private scans: the release tests need them
gh auth login
```

## Three kinds of release

The version says the kind, compared with the last tag (`git describe --tags --abbrev=0`): after 1.6.0 come 1.6.1
(patch), 1.7.0 (minor) or 2.0.0 (major); any other number is refused. `release.py --kind X.Y.Z` says which kind a version
is, and when building a patch `release.py` says if the change looks bigger than one (new files in `cellpipe/`, new
endpoints, other result file names or `run_info.json`, or more than 400 changed lines of the app's code). You decide.

| Kind | When | Tests (`tests/run.py release`) | Review | About (measured) |
|---|---|---|---|---|
| patch X.Y.Z+1 | fixes, wording, small changes; nothing new to learn, results saved as before | those of the files changed since the last tag (the table in `tests/run.py`), Safari only if `web/` changed, then `--check` | none needed (the tests carry it) | 10 min: tests 1–2, GitHub 5 |
| minor X.Y+1.0 | new features, steps, endpoints or result files | every test, the end-to-end ones, Chrome and Safari, then `--check` | `TEMPLATE.md` without its Major section | 10–20 min: tests 2, review 3–15, GitHub 5 |
| major X+1.0.0 | the workflow or saved results change in a way people must relearn or migrate | as minor | `TEMPLATE.md` with its **Major** section: every step walked through in a real browser by someone else, every changed page read as a whole, results of the last major opened, README rewritten | 30–45 min: as minor, plus the walk-through |

`--check` (a new install and an update from the version that is out now) runs for every kind. `tests/run.py release --full`
runs every test for a patch too. `release.py --publish` refuses if the level that ran is weaker than the kind needs, a
minor or major without its review, or a major without the Major section ticked. GitHub's CI and publishing are the same
for every kind.

## Each release, in this order

1. **Review** (minor and major; a patch skips this step). Someone who didn't make the changes (with Claude: a fresh agent with no context from the work) reviews
   the commit on main. The tests check the workflow (step 3 runs them all); the reviewer only reads, and only what tests
   can't judge: code that deletes or replaces results, new endpoints, the release scripts, wording, and whether each
   change has a test. It runs no tests, writes no tests and starts no app. What it would check by hand goes under
   *Tests to add* in `docs/reviews/<version>.md`, written from `docs/reviews/TEMPLATE.md`, as short as the change allows,
   with the Major section only for a major. Its first line is `Reviewed commit <hash>: passed`. Commit it.
   Then whoever releases writes the tests it listed (the long ones go in `tests/test_workflow.py`) and commits them:
   changes under `tests/` keep the review, and step 3 runs them.
2. **Docs.** README and these notes updated where the release changes what they say. Notes may change after the review.
3. **Build and release tests, on the Mac** (as many as the kind needs, with the private scans):
   ```
   uv run --no-project python release.py 1.6.0 "What's new, in a short line" "Another line"
   .venv/bin/python tests/run.py release
   ```
   The first sets the version and builds `dist/` (no tests: the second runs them). Its `version.json` has this version's notes and a
   history: the notes of every published release before it (the "- " lines of each release's text on GitHub, read with
   `gh`; drafts and pre-releases left out; the newest 40), so a copy several versions behind lists all it gets. If gh can't
   reach GitHub, the build stops before changing anything: log in (`gh auth status`) and run it again. To change what an
   older version says, edit that release's text on GitHub before building. The second runs the
   tests of the kind (see the table above), then `release.py --check`: a new install and an update from the version
   that is out now, each in a temporary home folder. On the Mac it also checks the app each copy puts in that home's
   Applications: after the new install it quits the app from the page, starts it again from that app, opens it once more
   (only the page opens), and quits; after the update it checks the app was made too. If all pass, it records the commit, the ZIP, the kind and the level in `dist/release-tests.json`.
4. **Overview.** A short summary of what the release contains, for whoever publishes it.
5. **Publish:**
   ```
   uv run --no-project python release.py --publish
   ```
   It refuses, with the reason and the command that fixes it, unless: the ZIP is exactly what's committed; the release
   tests the kind needs and `--check` passed for this commit and ZIP; the review (minor and major) is committed, passed,
   and nothing but notes and the version number changed since the commit it reviewed; gh is logged in. Then it pushes main, makes a **draft** release
   with the ZIP (the app's Update button doesn't see drafts), and pushes the tag.
6. **GitHub runs its tests on clean Macs and Windows** (`.github/workflows/release.yml` on the tag: the tests in `ci.yml`,
   on Apple Silicon, Intel and Windows; and on Windows `release.py --check-commit`: a new install with `Start.bat`, the
   Start menu entry, and the update from the release before). If they pass and the draft's files are exactly the tagged
   commit (`.github/release_check.py`), GitHub publishes the draft. Follow it with `gh run list --workflow release.yml`. If they fail, the draft stays a
   draft and nobody gets it: fix it, delete the draft, and release a new version.

## What runs where

| When | Where | What |
|---|---|---|
| each commit | your Mac (`.githooks/pre-commit`) | `tests/run.py commit`: only the test files that are staged |
| each push | your Mac (`.githooks/pre-push`) | `tests/run.py change` for what is pushed |
| push to main, pull request | GitHub (`ci.yml`) | `tests/run.py ci`: every test that needs no scans |
| a release | your Mac | `tests/run.py release`: by kind (above), with the scans, install and update |
| a version tag | GitHub (`release.yml`) | uses the `ci.yml` run of the same commit if it passed (else runs it), install and update on Windows, then publishes the draft |
| a minor or major release | a Windows PC, by hand | `docs/WINDOWS-CHECKLIST.md`: what GitHub's Windows can't show (about an hour) |

GitHub can't run the tests that need `sample_image/` (it's private): those run only on the Mac, in step 3.

GitHub's Macs are macOS 15 (Apple Silicon, `macos-15`) and macOS 15 (Intel, `macos-15-intel`), the oldest it offers.
The oldest the README promises are macOS 13 on Apple Silicon and 14 on Intel: those aren't run anywhere. For them
`release.py --check` checks that every library in `uv.lock` has a build for them (`OLDEST_MAC` in `release.py`).
When GitHub retires macOS 15, change the two names in `.github/workflows/ci.yml` to the oldest it then has.

GitHub's Windows is `windows-latest` (Windows Server). It runs every test that needs no scans and no Chrome (the pages are
tested on the Macs: Edge is Chrome's engine), and the new install and update. Double-clicking, SmartScreen, OneDrive,
sleep and the Recycle Bin on a real PC are in `docs/WINDOWS-CHECKLIST.md`.
