Reviewed commit <hash>: passed

<!-- Which kind of release this is: uv run --no-project python release.py --kind <version>
       patch (X.Y.Z+1): no review needed; the tests of what changed carry it. If you write one, it is checked like a minor's.
       minor (X.Y+1.0): this file without the section "Major" (it is left out of the check; delete it or leave it).
       major (X+1.0.0): this file with the section "Major" done and ticked.
     Copy this file to docs/reviews/<version>.md (e.g. 1.6.0.md) and commit it. release.py --publish reads the first line:
     the full or short hash of the commit on main that was reviewed, and "passed" or "failed". After that commit only notes
     (README.md, docs/RELEASES.md, docs/reviews/), the version lines of pyproject.toml and uv.lock, and tests/ (the tests
     listed under "Tests to add") may change, else --publish asks for a new review. --publish also refuses while a box below is unticked ("- [ ]"; tick with "- [x]",
     or write why it doesn't apply after it and tick it) or while "What this release contains" is empty.
     The reviewer is someone who didn't make the changes (with Claude: a fresh agent). -->

# Review of version <version>

Since the last release: `git log --oneline v<last>..<hash>`

<!-- The workflow itself (steps 1–4, saving, results only, old results, install and update) is checked by
     `tests/run.py release`, which --publish requires. The reviewer only reads: no tests run, no tests written, no app
     started. Read only what tests can't judge, and keep the review as short as the change allows. Anything you would
     check by hand goes under "Tests to add"; whoever releases writes those tests before running the release tests. -->

## Read

- [ ] New or changed code that deletes, renames or replaces results or scans: safe, and has a test
- [ ] New endpoints: they stay inside the folders they are for
- [ ] Release scripts and workflows, if changed: nothing untested can be published
- [ ] Every change since the last release has a test; missing ones are listed under "Tests to add"
- [ ] Wording and look of what changed: plain, consistent with the rest of the app
- [ ] README and docs/RELEASES.md say what the release changes

## Major (major only)

<!-- Only for a major release (X+1.0.0); release.py --publish ignores this section for the others. -->

- [ ] Every step walked through in a real browser by someone who didn't make the change, on real scans
- [ ] Design and wording of every page that changed, read as a whole and not only the changed lines
- [ ] Results saved by the last major version (vX.0.0 or later) open, show and process again as before (name the folder tried)
- [ ] README rewritten where it changed, not only patched

## What this release contains

<!-- A short overview for whoever publishes it: what people will notice, what changed underneath, anything to watch. -->

## Tests to add

<!-- One line each: what the test checks, and in which tests/test_*.py. "none" if every change has one. -->

## Found

What was wrong and how it was fixed, or "nothing".
