"""Which tests to run when. From the project's folder, with the Python of the app (.venv/bin/python).

When (one rule, for people and agents alike):
    a small edit (wording, a style, a key, a message)   no tests; update a test it obviously breaks
    while building a feature                            only its own tests:  pytest tests/test_x.py -q -k name
    a large change is done                              tests/run.py change <files>, once
    a push                                              the pre-push hook runs change for what is pushed
    a release                                           tests/run.py release
Don't run quick, change or release again after each fix: rerun only the tests that failed.

    tests/run.py quick                          all rules on made-up data, and every step opened once in Chrome (about 15 s)
    tests/run.py change web/app.js app.py ...   quick, and all tests of the files that were changed
    tests/run.py change --since FOLDER          the same; what was changed is found by comparing with another copy of the project
    tests/run.py change --since REVISION        the same, compared with a git commit (e.g. origin/main)
    tests/run.py ci                             what GitHub runs (.github/workflows/ci.yml): every test except the release ones;
                                                without sample_image/ those that need scans are skipped
    tests/run.py release                        before a release, as much as its kind needs (the version built in dist/
                                                compared with the last tag vX.Y.Z), then release.py --check (new install and
                                                update) with the build in dist/, for every kind:
                                                  a patch (X.Y.Z+1): the tests of the files changed since the last tag (as
                                                    change does, with their end-to-end ones); Safari only if web/ changed
                                                  a minor or major: every test, also the end-to-end ones marked release,
                                                    the pages also in Safari's engine
                                                If all pass in a clean git clone, it writes dist/release-tests.json (with the
                                                kind and the level that ran), which release.py --publish asks for.
    tests/run.py release --full                 the same with every test, whatever the kind
    tests/run.py commit                         the git hook before a commit (.githooks): only the test files that are staged
                                                (the push runs the rest)
    tests/run.py push                           the git hook before a push: change, for what is pushed (git gives it the commits)
"""
import filecmp
import fnmatch
import glob
import hashlib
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
sys.path.insert(0, ROOT)
import release      # noqa: E402  the kind of a release, and what changed since the last one
AT_ONCE = 4         # pytests side by side
ALL = "*"

# changed file -> the tests it needs (tests/test_<name>.py) besides the quick ones, and what else to do. The first line that
# fits counts. A file that is not here needs all tests.
TABLE = [
    ("*.md docs/* LICENSE .gitignore",       "", ""),
    (".github/release_check.py",             "release", ""),
    (".github/* .githooks/*",                "", "Hooks changed: commit once to see them work. CI changed: look at its first run on GitHub."),
    ("web/*",                                "page suggest", "Layout or look changed: one screenshot of that step. New button or dialog: click it once."),
    ("app.py",                               ALL, "New address or message on the page: look at it once."),
    ("cellpipe/core.py cellpipe/pipeline.py cellpipe/survey.py cellpipe/particles_*.py cellpipe/zstack.py cellpipe/brightness.py",
                                             ALL, "Counts meant to change: say so, with the numbers of one folder before and after."),
    ("cellpipe/colonies.py",                 "colonies zstack app page", "Counts meant to change: say so, with the numbers of one folder before and after."),
    ("cellpipe/plots.py",                    "app days green by_hand experiments sharing page profile", "One picture of the plot that changed."),
    ("cellpipe/methods.py",                  "app green by_hand sharing learn suggest", ""),
    ("cellpipe/learn.py",                    "learn page suggest", "Suggestions changed: one screenshot of step 3 with one, and of Settings."),
    ("cellpipe/overview.py",                 "overview page", "One picture of an overview, if it looks different."),
    ("cellpipe/report.py",                   "report sharing", ""),
    ("cellpipe/thumbs.py cellpipe/old_thumbs.py",                   "thumbs differences renamed page", "One screenshot of steps 2 and 3: the pictures still show."),
    ("cellpipe/launcher.py",                 "launcher updates release page", "Opened from Applications: run the release level, which starts it for real."),
    ("cellpipe/updates.py start.py Start.* .gitattributes release.py", "updates launcher release sharing renamed page learn",
                                             "Start.bat and the first installation are only tried by the release level: run it before the next release."),
    ("pyproject.toml uv.lock .python-version", ALL,
                                             "A library was added or changed: don't wait for the release. Build, then run the release level now, because only that installs it."),
    ("tests/conftest.py",                    ALL, ""),
    ("tests/browser.py tests/page.js tests/safari.swift", "page suggest", ""),
    ("tests/run.py",                         "release", ""),
    ("compare_engines.py preview_orientation.py", "", ""),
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
                 and not ((x.startswith(".") and x not in (".github", ".githooks")) or os.path.islink(os.path.join(d, x)))]
        out |= {os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/") for f in fs
                if f not in (".DS_Store", "app_config.json", "scan_facts.json", "learned_brightness.json") and not f.endswith(".pyc")}
    return out


def differing(other):
    mine, theirs = files(ROOT), files(other)
    return sorted((mine ^ theirs) | {f for f in mine & theirs if not filecmp.cmp(os.path.join(ROOT, f), os.path.join(other, f), shallow=False)})


def git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def since_commit(rev):
    """Files that differ between a git commit and the files here now (committed or not)."""
    out = git("diff", "--name-only", "-z", rev)
    if out is None:
        sys.exit(f"{rev} is neither a folder nor a git commit here.")
    return sorted(f for f in out.split("\0") if f)


EMPTY = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"       # git's empty tree: compared with it, every file is changed


def pushed():
    """What a push sends, from the lines git gives the pre-push hook: <local ref> <local sha> <remote ref> <remote sha>."""
    changed = set()
    for line in sys.stdin.read().splitlines():
        _, local, _, remote = line.split()
        if set(local) == {"0"}:         # a branch or tag is deleted
            continue
        base = remote if set(remote) != {"0"} and git("cat-file", "-e", remote + "^{commit}") is not None else \
            (git("merge-base", local, "origin/main") or "").strip() or EMPTY
        changed |= set(since_commit(base))
    return sorted(changed)


def staged():
    return sorted(f for f in (git("diff", "--cached", "--name-only", "-z") or "").split("\0") if f)


def pytest(args, shared):
    t = time.time()
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", *args], cwd=ROOT, capture_output=True, text=True,
                       env={**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},     # set by git for its hooks
                            "CELLPIPE_TEST_SHARED": shared})
    last = (r.stdout.strip().splitlines() or ["?"])[-1].strip("= ")
    ok = r.returncode in (0, 5)         # 5: nothing to run here, e.g. only release tests in the file
    print(f"{'ok  ' if ok else 'FAIL'} {time.time() - t:4.0f} s  {' '.join(a for a in args if not a.startswith('--'))[:76]:76}  {last}", flush=True)
    return ok, r.stdout + r.stderr


def run(tests, more=()):
    """All tests of the files named, side by side, and the quick ones of the others. The output of those that fail."""
    path = "tests/test_{}.py".format
    order = sorted(tests, key=lambda n: (FIRST + [n]).index(n))
    jobs = [[x, *more] for x in LONG if "colonies" in tests]
    jobs += [[path(n), *more, *(f"--deselect={x}" for x in LONG if x.startswith(path(n)))] for n in order]
    rest = [n for n in names() if n not in tests]
    if "page" in rest:          # opening the pages is the longest quick part: a job of its own
        jobs.append([path("page"), "--quick"])
    rest = [n for n in rest if n != "page"]
    parts = [rest[i::AT_ONCE] for i in range(AT_ONCE)]      # the rest spread over the jobs that run side by side
    jobs += [[*map(path, p), "--quick"] for p in parts if p]
    with tempfile.TemporaryDirectory(prefix="cellpipe-tests-") as shared, ThreadPoolExecutor(AT_ONCE) as pool:
        done = list(pool.map(lambda a: pytest(a, shared), jobs))
    return [out for ok, out in done if not ok], [ln for _, out in done for ln in out.splitlines() if ln.startswith("SKIPPED")]


def built():
    """The version in dist/version.json, or None."""
    return release.read(os.path.join(ROOT, "dist", "version.json")).get("version")


def plan(full=False):
    """(level, tests, pytest options, says) for tests/run.py release: 'patch' runs the tests of what changed since the last
    tag, 'full' every test. Exits if the version built doesn't follow the last release."""
    version = built()
    if not version:         # nothing built: everything runs, and install() says it isn't finished
        return "full", names(), ["--safari", "--release"], "Nothing is built yet: every test."
    k, last, why = release.kind_of(version)
    if not k:
        sys.exit(why)
    head = f"Version {version}, a {k} release" + (f" after {last}" if last else "")
    if full or k != "patch":
        return "full", names(), ["--safari", "--release"], f"{head}: every test, the end-to-end ones and Safari too."
    changed = release.changed_since(f"v{last}")
    tests = needed(changed)[0]
    safari = any(f.startswith("web/") for f in changed)
    return ("patch", tests, ["--release", *(["--safari"] if safari else [])],
            f"{head}: the tests of what changed since v{last} ({len(changed)} files){', Safari too' if safari else ''}, "
            "the quick ones of the rest.")


def main(level="", *args):
    t, also, skipped, start = time.time(), [], [], None
    if level == "commit" and not args:
        own = [f for f in staged() if re.fullmatch(r"tests/test_\w+\.py", f) and os.path.exists(os.path.join(ROOT, f))]
        if not own:
            return print("No test files staged: no tests before the commit (the push runs them).")
        print("The staged test files before the commit (skip once with: git commit --no-verify).", flush=True)
        with tempfile.TemporaryDirectory(prefix="cellpipe-tests-") as shared:
            ok, out = pytest(own, shared)
        bad, skipped = ([] if ok else [out]), [ln for ln in out.splitlines() if ln.startswith("SKIPPED")]
    elif level == "quick" and not args:
        bad, skipped = run([])
    elif level in ("change", "push") and (args or level == "push"):
        if level == "push":
            changed = pushed()
            print("Tests for what is pushed (skip once with: git push --no-verify).", flush=True)
        elif args[0] == "--since" and len(args) == 2:
            changed = differing(args[1]) if os.path.isdir(args[1]) else since_commit(args[1])
        else:
            changed = [os.path.relpath(os.path.abspath(a), ROOT).replace(os.sep, "/") for a in args]
        if not changed:
            return print("Nothing was changed.")
        tests, also = needed(changed)
        print("Changed:", ", ".join(changed))
        bad, skipped = run(tests)
    elif level == "ci" and not args:
        bad, skipped = run(names())
    elif level == "release" and args in ((), ("--full",)):
        start = clean_commit()
        if not start:
            print("There are uncommitted changes (or this isn't a git clone): the tests run, but release.py --publish won't accept them.", flush=True)
        ran, tests, more, says = plan(full=bool(args))
        print(says, flush=True)
        bad, skipped = run(tests, more=more)
        if "--safari" not in more:      # Safari is left out on purpose
            skipped = [s for s in skipped if "--safari" not in s]
        if skipped:         # before a release nothing may be left out quietly
            bad.append("These tests didn't run:\n" + "\n".join(skipped))
    else:
        sys.exit(__doc__)
    for out in bad:
        print("\n" + out)
    print(f"{'FAILED' if bad else 'Passed'} in {time.time() - t:.0f} s.")
    if level in ("ci", "commit", "push"):       # what can't run here, in one line
        n = sum(int(m[1]) for m in (re.match(r"SKIPPED \[(\d+)\]", x) for x in skipped) if m)
        skipped = [f"{n} tests were skipped because they need what isn't here (most: the sample scans)."] if n else []
    for x in [] if bad else [s for s in skipped if "--safari" not in s] + also:
        print("Also:", x)
    if bad:
        sys.exit(1)
    if level == "release":
        install(start, ran)


def clean_commit():
    """The commit here, if nothing differs from it; else None."""
    if git("status", "--porcelain") != "":
        return None
    return (git("rev-parse", "HEAD") or "").strip() or None


def record(start, ran):
    """dist/release-tests.json: the commit and the build these release tests passed for, the kind of the release and the level
    that ran (patch or full). release.py --publish needs it."""
    if not start or clean_commit() != start:
        return print("Not recorded for release.py --publish: something was changed or committed while the tests ran, "
                     "or there were uncommitted changes. Commit, build again, and run this again.")
    with open(os.path.join(ROOT, "dist", "microscopy-image-processing.zip"), "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    version = built()
    with open(os.path.join(ROOT, "dist", "release-tests.json"), "w") as fh:
        json.dump({"commit": start, "sha256": sha, "version": version, "kind": release.kind_of(version)[0] if version else None,
                   "level": ran, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}, fh)
    print(f"Recorded in dist/release-tests.json: the {ran} release tests passed for commit {start[:7]} and this build.")


def install(start=None, ran="full"):
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as fh:
        version = tomllib.load(fh)["project"]["version"]
    try:
        with open(os.path.join(ROOT, "dist", "version.json")) as fh:
            built = json.load(fh)["version"]
    except OSError:
        built = None
    if built != version:
        sys.exit(f"Not finished: version {version} isn't built, so a new install and the update were not tried. Build it with release.py, then run this again.")
    code = subprocess.call([sys.executable, "release.py", "--check"], cwd=ROOT)
    if code == 0:
        record(start, ran)
    sys.exit(code)


if __name__ == "__main__":
    main(*sys.argv[1:])
