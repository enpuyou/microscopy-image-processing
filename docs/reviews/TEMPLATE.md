Reviewed commit <hash>: passed

<!-- Copy this file to docs/reviews/<version>.md (e.g. 1.6.0.md) and commit it. release.py --publish reads the first line:
     the full or short hash of the commit on main that was reviewed, and "passed" or "failed". After that commit only notes
     (README.md, docs/RELEASES.md, docs/reviews/) and the version lines of pyproject.toml and uv.lock may change, else
     --publish asks for a new review. --publish also refuses while a box below is unticked ("- [ ]"; tick with "- [x]",
     or write why it doesn't apply after it and tick it) or while "What this release contains" is empty.
     The reviewer is someone who didn't make the changes (with Claude: a fresh agent). -->

# Review of version <version>

Since the last release: `git log --oneline v<last>..<hash>`

## The workflow, end to end (each: works / what failed)

- [ ] Step 1: choose the scan folder and the results folder; past scans list; opening one again
- [ ] Processing: a new folder, and one processed before
- [ ] Step 2: positions, turning a scan, the check
- [ ] Step 3: images, one brightness adjustment, undo, the check
- [ ] Save: the first time everything, after an adjustment only the changed images
- [ ] Step 4: plots, the plot over days, the methods text
- [ ] Results only (scans not connected)
- [ ] Update from the version that is out now, and a new install (`tests/run.py release` does both through `release.py --check`)

## Tests

- [ ] Every change since the last release has a test; missing ones were added (list them)
- [ ] `tests/run.py release` passed (with `sample_image/`); its time
- [ ] New end-to-end steps were added to `tests/test_workflow.py` where the workflow changed

## Docs

- [ ] README and docs/RELEASES.md say what the release changes

## What this release contains

<!-- A short overview for whoever publishes it: what people will notice, what changed underneath, anything to watch. -->

## Found

What was wrong and how it was fixed, or "nothing".
