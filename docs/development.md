# Development

This page describes how the code is organised and how it is tested, for anyone working on the app itself.

- [Getting the code](#getting-the-code)
- [Code layout](#code-layout)
- [Tests](#tests)
- [Releases](#releases)

The processing method is documented in [method.md](method.md) and the files it writes in [output.md](output.md).

## Getting the code

Development requires a `git clone` of the repository. The ZIP download that users install leaves out everything the app
does not need to run, namely the tests, `docs/`, `release.py`, `compare_engines.py`, `preview_orientation.py` and the
GitHub and git-hook configuration (see `.gitattributes`). A clone does not update itself through the app; use
`git pull`. The app also does not add a clone to Applications or the Start menu, since a clone is for working on the
app rather than for using it.

## Code layout

The app is a local web application: a Python server built on the standard library, serving a plain HTML and JavaScript
page. The processing lives in the `cellpipe` package, which both the app and the command line use.

**Entry points**

| File | Purpose |
|---|---|
| `app.py`, `web/` | The local web app and its page. It listens on http://127.0.0.1:8765, which only this computer can reach. |
| `process.py` | The command line, which runs the same processing as the app (see [install.md](install.md#command-line)). |
| `start.py` | Starts the app and installs updates. `Start.command` and `Start.bat` run it. It uses only the standard library and runs outside the app's `.venv`, so the app's files and libraries can be replaced while it waits. |

**Processing (`cellpipe/`)**

| File | Purpose |
|---|---|
| `pipeline.py` | Processes one scan folder into a complete, self-contained results folder, as listed in [output.md](output.md). |
| `core.py` | Reading `.nd2` files, orientation and retakes, brightness and contrast, and the original pixel counter, shared by both engines. |
| `survey.py` | Reads what an experiment's scans are from the metadata in each `.nd2` file and reports what looks unusual: file metadata, folder names, layout and other checks. No pixels are read. |
| `brightness.py` | Suggests a single brightness range for an experiment without a red channel, from its images. |
| `particles_py.py` | A Python re-implementation of Fiji's threshold and *Analyze Particles*, following ImageJ's definitions of each measurement. |
| `particles_ij.py` | The same analysis through real ImageJ code with pyimagej, running headless. |
| `zstack.py` | Z-stack sums: every slice added up per channel, as Fiji's *Z Project > Sum Slices* does. |
| `colonies.py` | Traces colonies through the slices of a z-stack and measures how large and how deep each one is and how much of it is dead. A colony's edge is set relative to the brightest part nearby, so that deep, dimmer colonies are not lost. |
| `overview.py` | The stitched overview of a sample (a Nikon "Large Image") and where the other scans were taken on it, from the stage positions and pixel sizes recorded in each file. It is for display only; nothing is counted on an overview. |
| `plots.py` | The plots, made with matplotlib in the lab's publication style, each with the table of numbers it shows (see [plots.md](plots.md)). |
| `methods.py` | Drafts the methods paragraph on step 4 from each saved folder's `run_info.json` and `summary.csv`. |
| `learn.py` | Learns how the person using this computer sets brightness and contrast on step 3 and suggests it, stored in `learned_brightness.json`. A suggestion is applied only when the user clicks it. |

**App support (`cellpipe/`)**

| File | Purpose |
|---|---|
| `thumbs.py` | Small copies of the result images for showing pages quickly. They are kept in the app's own cache on each computer, never in a results folder, and old or unused copies are removed when the app starts. |
| `old_thumbs.py` | Moves the small copies that results made before version 1.6 kept in `images/thumbs/` into the cache, once per results folder. It is to be removed in a later release. |
| `launcher.py` | Creates the app in `/Applications` on macOS (`~/Applications` on a standard account), with an `Info.plist`, the icon `web/AppIcon.icns` and a script that runs `start.py`, and the Start menu entry on Windows. It is not created for a git clone. |
| `report.py` | Prepares the text for *Report a problem* (see [troubleshooting.md](troubleshooting.md#reporting-a-problem)). Nothing is sent from here. |
| `updates.py` | Looks for a new release on GitHub and downloads and verifies it; `start.py` then swaps the files while the app is not running. |

**Development tools and other files**

| File | Purpose |
|---|---|
| `release.py` | Makes a release (only in a git clone; see [RELEASES.md](RELEASES.md)). |
| `compare_engines.py` | Compares the results of the Python engine with real ImageJ, matching particles by centroid and comparing each measurement. |
| `preview_orientation.py` | An older contact sheet for checking the automatic orientation, now replaced by step 2 of the app. |
| `tests/` | The automated tests. |
| `.github/`, `.githooks/` | GitHub's tests and its publishing of releases, and the local tests run before a commit and a push. |
| `docs/reviews/` | The review of each release, which `release.py --publish` requires. |

## Tests

Set up the development environment and enable the git hooks once per clone:

```bash
uv sync --group dev
git config core.hooksPath .githooks
```

Tests are run through `tests/run.py` at one of several levels:

```bash
.venv/bin/python tests/run.py quick
.venv/bin/python tests/run.py change web/app.js app.py
.venv/bin/python tests/run.py ci
.venv/bin/python tests/run.py release
```

| Level | When to use it | Time |
|---|---|---|
| `quick` | A fast check: every rule on made-up data, and each step of the page opened once in Chrome. | about 15 s |
| `change <files>` | Once a large change is done. Runs `quick` and the tests of every changed file. | 15–80 s |
| `ci` | What GitHub runs: every test except the release ones. | |
| `release` | Before a release. For a minor or major release it runs every test, including the long end-to-end tests in `tests/test_workflow.py` (marked `release`) and the pages in Safari's engine. For a patch it runs the tests of what changed since the last release. Every kind also includes a fresh install and an update. | about 7 min |

The table at the top of `tests/run.py` lists which tests each file needs. `uv run --group dev pytest` runs every test
except the release ones in sequence, and `--release` adds them.

With the hooks enabled, a commit runs only the test files it stages, and a push runs the `change` level for what is
pushed. `git commit --no-verify` or `git push --no-verify` skips the hook once. GitHub runs the `ci` level on every push
to `main` and on every pull request, on an Apple silicon Mac, an Intel Mac and Windows (`.github/workflows/ci.yml`).

The tests cover the checks on step 1, scans without red, orientation and retakes, counting, z-stack sums, processing and
saving, recognition of scans, the plots including the plot over days, results-only mode and the methods text. They run
on copies in a temporary folder and never touch real results. Tests that need real scans use `sample_image/`, which is
not part of the repository, and are skipped when it is absent.

## Releases

The steps for making and publishing a release are in [RELEASES.md](RELEASES.md).
