# Notes for coding agents

## Tests: when, and how much

The rule (also at the top of `tests/run.py`):

| Situation | What to run |
|---|---|
| A small edit (wording, a style, a key, a message) | No tests. Update a test the edit obviously breaks. |
| While building a feature | Only its own tests: `.venv/bin/python -m pytest tests/test_x.py -q -k name` |
| After a fix | Only the tests that failed, not a whole level again |
| A large change is done | `.venv/bin/python tests/run.py change <changed files>`, once |
| A commit | The hook runs only the staged `tests/test_*.py` files |
| A push | The hook runs `change` for what is pushed |
| A release | `.venv/bin/python tests/run.py release` (everything, Safari's engine, install and update) |

Levels take about: `quick` 15 s, `change` 15–80 s, `release` about 7 min. Don't run `release` or `ci` outside a release.
Tests marked `slow` are left out of `quick` only; `change`, `ci` and `release` run them.

## Subagents

A subagent's brief names the exact test file it may run. Subagents don't run `change`, `release` or `ci`.
The session that started them runs the level once at the end.

## Release review

The reviewer of a release (a fresh agent) only reads: no tests run, no tests written, no app started. Missing tests go
under *Tests to add* in `docs/reviews/<version>.md`; the release session writes them, then runs `tests/run.py release`
once. GitHub tests the tag once (it reuses the run of the push to main).

## Checking the page

- Check pages as text (accessibility tree, page text, a line of JavaScript), not pictures.
- At most one screenshot per changed page, at half size. Never read the same picture twice.
- Keep one preview server running; don't stop and start it for each check.

## Other rules

- Never `git push` without the owner's go-ahead for that push.
- Work on a test copy of the results (own `CELLPIPE_CONFIG` and port), never the owner's results folder.
- `docs/PROGRESS.md` holds the history and how to restart; `docs/RELEASES.md` the release steps.
