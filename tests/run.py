"""Which tests to run when. From the project's folder, with the Python of the app (.venv/bin/python):

    tests/run.py quick                          after each edit: all rules on made-up data, and every step opened once in Chrome
    tests/run.py change web/app.js app.py ...   before handing a change over: quick, and all tests of the files that were changed
    tests/run.py change --since FOLDER          the same; what was changed is found by comparing with another copy of the project
    tests/run.py release                        before a release: every test, the pages also in Safari's engine, and then
                                                release.py --check (new install and update) with the build in dist/
"""
import filecmp
import fnmatch
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AT_ONCE = 4         # pytests side by side
ALL = "*"

# changed file -> the tests it needs (tests/test_<name>.py) besides the quick ones, and what else to do. The first line that
# fits counts. A file that is not here needs all tests.
TABLE = [
    ("*.md docs/* LICENSE .gitignore",       "", ""),
    ("web/*",                                "page", "Layout or look changed: one screenshot of that step. New button or dialog: click it once."),
    ("app.py",                               ALL, "New address or message on the page: look at it once."),
    ("cellpipe/core.py cellpipe/pipeline.py cellpipe/survey.py cellpipe/particles_*.py cellpipe/zstack.py cellpipe/brightness.py",
                                             ALL, "Counts meant to change: say so, with the numbers of one folder before and after."),
    ("cellpipe/colonies.py",                 "colonies zstack app page", "Counts meant to change: say so, with the numbers of one folder before and after."),
    ("cellpipe/plots.py",                    "app days green by_hand experiments sharing page", "One picture of the plot that changed."),
    ("cellpipe/methods.py",                  "app green by_hand sharing", ""),
    ("cellpipe/overview.py",                 "overview page", "One picture of an overview, if it looks different."),
    ("cellpipe/report.py",                   "report sharing", ""),
    ("cellpipe/updates.py start.py Start.* .gitattributes release.py", "updates release sharing page",
                                             "Start.bat and the first installation are only tried by the release level: run it before the next release."),
    ("pyproject.toml uv.lock .python-version", ALL,
                                             "A library was added or changed: don't wait for the release. Build, then run the release level now, because only that installs it."),
    ("tests/conftest.py",                    ALL, ""),
    ("tests/browser.py tests/page.js tests/safari.swift", "page", ""),
    ("tests/run.py compare_engines.py preview_orientation.py", "", ""),
]
# these take half a minute each, so each gets a pytest of its own
LONG = ["tests/test_colonies.py::test_checks_stay_unless_the_result_changes", "tests/test_colonies.py::test_colonies_are_found_saved_and_found_again"]
FIRST = ["app", "green", "by_hand", "zstack", "experiments", "page"]         # the next longest, started first


def names():
    return sorted(os.path.basename(p)[5:-3] for p in glob.glob(os.path.join(ROOT, "tests", "test_*.py")))


def needed(changed):
    """(names of the tests, what else to do) for these files."""
    tests, also = set(), []
    for f in changed:
        own = re.fullmatch(r"tests/test_(\w+)\.py", f)
        if own:
            tests |= {own[1]} & set(names())
            continue
        which, more = next(((t, m) for pats, t, m in TABLE if any(fnmatch.fnmatch(f, p) for p in pats.split())), (ALL, f"{f} is not in the table of tests/run.py."))
        tests |= set(names() if which == ALL else which.split())
        if more and more not in also:
            also.append(more)
    return tests, also


def files(root):
    out = set()
    for d, ds, fs in os.walk(root):
        ds[:] = [x for x in ds if x not in (".venv", ".git", "__pycache__", "dist", "sample_image", "old_scripts", "node_modules")
                 and not (x.startswith(".") or os.path.islink(os.path.join(d, x)))]
        out |= {os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/") for f in fs
                if f not in (".DS_Store", "app_config.json", "scan_facts.json") and not f.endswith(".pyc")}
    return out


def differing(other):
    mine, theirs = files(ROOT), files(other)
    return sorted((mine ^ theirs) | {f for f in mine & theirs if not filecmp.cmp(os.path.join(ROOT, f), os.path.join(other, f), shallow=False)})


def pytest(args, shared):
    t = time.time()
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", *args], cwd=ROOT, capture_output=True, text=True,
                       env={**os.environ, "CELLPIPE_TEST_SHARED": shared})
    last = (r.stdout.strip().splitlines() or ["?"])[-1].strip("= ")
    ok = r.returncode == 0
    print(f"{'ok  ' if ok else 'FAIL'} {time.time() - t:4.0f} s  {' '.join(a for a in args if not a.startswith('--'))[:76]:76}  {last}", flush=True)
    return ok, r.stdout + r.stderr


def run(tests, more=()):
    """All tests of the files named, side by side, and the quick ones of the others. The output of those that fail."""
    path = "tests/test_{}.py".format
    order = sorted(tests, key=lambda n: (FIRST + [n]).index(n))
    jobs = [[x, *more] for x in LONG if "colonies" in tests]
    jobs += [[path(n), *more, *(f"--deselect={x}" for x in LONG if x.startswith(path(n)))] for n in order]
    rest = [n for n in names() if n not in tests]
    for part in ([n for n in rest if n == "page"], [n for n in rest if n != "page"]):       # opening the pages takes as long as all the others
        if part:
            jobs.append([*map(path, part), "--quick"])
    with tempfile.TemporaryDirectory(prefix="cellpipe-tests-") as shared, ThreadPoolExecutor(AT_ONCE) as pool:
        done = list(pool.map(lambda a: pytest(a, shared), jobs))
    return [out for ok, out in done if not ok], [ln for _, out in done for ln in out.splitlines() if ln.startswith("SKIPPED")]


def main(level="", *args):
    t, also, skipped = time.time(), [], []
    if level == "quick" and not args:
        bad, skipped = run([])
    elif level == "change" and args:
        changed = differing(args[1]) if args[0] == "--since" and len(args) == 2 else [os.path.relpath(os.path.abspath(a), ROOT).replace(os.sep, "/") for a in args]
        if not changed:
            return print("Nothing was changed.")
        tests, also = needed(changed)
        print("Changed:", ", ".join(changed))
        bad, skipped = run(tests)
    elif level == "release" and not args:
        bad, skipped = run(names(), more=["--safari"])
        if skipped:         # before a release nothing may be left out quietly
            bad.append("These tests didn't run:\n" + "\n".join(skipped))
    else:
        sys.exit(__doc__)
    for out in bad:
        print("\n" + out)
    print(f"{'FAILED' if bad else 'Passed'} in {time.time() - t:.0f} s.")
    for x in [] if bad else [s for s in skipped if "--safari" not in s] + also:
        print("Also:", x)
    if bad:
        sys.exit(1)
    if level == "release":
        install()


def install():
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as fh:
        version = tomllib.load(fh)["project"]["version"]
    try:
        with open(os.path.join(ROOT, "dist", "version.json")) as fh:
            built = json.load(fh)["version"]
    except OSError:
        built = None
    if built != version:
        sys.exit(f"Not finished: version {version} isn't built, so a new install and the update were not tried. Build it with release.py, then run this again.")
    sys.exit(subprocess.call([sys.executable, "release.py", "--check"], cwd=ROOT))


if __name__ == "__main__":
    main(*sys.argv[1:])
