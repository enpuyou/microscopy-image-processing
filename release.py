"""Make a release that the app's Update button offers to everyone.

    uv run --no-project python release.py 1.1.0 "Legend can go on the side" "Plot titles are centered"
        sets the version, runs the tests, commits, and builds the two files in dist/. Nothing leaves
        this computer.
    uv run --no-project python release.py --check
        installs the built ZIP as a new user would (Start.command, nothing downloaded before), and updates
        the version that is out now to it with the Update button's way. Says how long each took.
    .venv/bin/python tests/run.py release
        every test, the end-to-end ones too, and --check; records in dist/release-tests.json that they passed for this commit and ZIP.
    uv run --no-project python release.py --publish
        refuses unless: the ZIP is exactly what's committed, tests/run.py release and --check passed for it, docs/reviews/<version>.md
        is committed and nothing but notes changed since the commit it reviewed, and gh is logged in. Then pushes main, makes a
        DRAFT release with dist/ (the app's Update button doesn't see drafts), and pushes the tag. GitHub then runs its tests on the
        tag (.github/workflows/release.yml) and publishes the draft only if they pass and the draft is exactly that commit.

The notes are what people see under "What's new". See cellpipe/updates.py for how the app uses the files.
"""
import hashlib
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import urllib.request
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(ROOT, "dist")
NAME = "thb-confocal-process"


def sh(*cmd, out=False):
    r = subprocess.run(cmd, cwd=ROOT, check=True, stdout=subprocess.PIPE if out else None)
    return r.stdout.decode().strip() if out else None


def build(version, notes, dist=DIST, ref="HEAD"):
    """dist/thb-confocal-process.zip (the app plus files.json) and dist/version.json."""
    raw = subprocess.run(["git", "archive", "--format=zip", f"--prefix={NAME}/", ref], cwd=ROOT, check=True,
                         stdout=subprocess.PIPE).stdout
    shutil.rmtree(dist, ignore_errors=True)
    os.makedirs(dist)
    path, files = os.path.join(dist, NAME + ".zip"), {}
    with zipfile.ZipFile(io.BytesIO(raw)) as src, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for i in src.infolist():
            if i.is_dir():
                continue
            body = src.read(i)
            files[i.filename[len(NAME) + 1:]] = hashlib.sha256(body).hexdigest()
            z.writestr(i, body, zipfile.ZIP_DEFLATED)      # i keeps Start.command runnable
        z.writestr(f"{NAME}/files.json", json.dumps({"version": version, "files": files}, indent=1))
    with open(path, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    with open(os.path.join(dist, "version.json"), "w") as fh:
        json.dump({"version": version, "notes": list(notes), "sha256": sha}, fh, indent=1)
    return files


def prepare(version, notes):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version) or not notes:
        sys.exit(__doc__)
    if sh("git", "status", "--porcelain", out=True):
        sys.exit("Commit your changes first.")
    if sh("git", "branch", "--show-current", out=True) != "main":
        sys.exit("Switch to main first.")
    tags = [t[1:] for t in sh("git", "tag", "--list", "v*", out=True).split()]
    if any(tuple(map(int, t.split("."))) >= tuple(map(int, version.split("."))) for t in tags):
        sys.exit(f"Choose a version above {max(tags, key=lambda t: tuple(map(int, t.split('.'))))}.")
    p = os.path.join(ROOT, "pyproject.toml")
    with open(p) as fh:
        s = fh.read()
    with open(p, "w") as fh:
        fh.write(re.sub(r'(?m)^version = ".*"', f'version = "{version}"', s, count=1))
    sh("uv", "lock", "--quiet")
    sh("uv", "run", "--group", "dev", "pytest", "-q")
    if sh("git", "status", "--porcelain", out=True):
        sh("git", "commit", "-qam", f"Version {version}")
    files = build(version, notes)
    print(f"Built version {version}: {len(files)} files in dist/. Now run every test, a new install and the update with:  "
          ".venv/bin/python tests/run.py release")


class Copy:
    """One unpacked copy of the app, started with Start.command. No page is opened: what the app would open is noted."""

    def __init__(self, home, zipped, port, **env):
        self.port, self.app, self.log = port, os.path.join(home, NAME), os.path.join(home, "log.txt")
        with zipfile.ZipFile(zipped) as z:
            z.extractall(home)
            for i in z.infolist():
                os.chmod(os.path.join(home, i.filename), (i.external_attr >> 16) & 0o777 or 0o644)
        shown = os.path.join(home, "browser.sh")
        with open(shown, "w") as fh:
            fh.write(f'#!/bin/bash\necho "$1" >> "{home}/opened.txt"\n')
        os.chmod(shown, 0o755)
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("UV", "VIRTUAL", "CELLPIPE", "PYTHON"))}
        self.t = time.time()
        self.p = subprocess.Popen([os.path.join(self.app, "Start.command")], cwd="/", stdin=subprocess.DEVNULL, start_new_session=True,
                                  stdout=open(self.log, "w"), stderr=subprocess.STDOUT, env={**clean, "BROWSER": shown, "CELLPIPE_PORT": str(port),
                                  "CELLPIPE_RESULTS_HOME": os.path.join(home, "results"), **env})

    def ask(self, path, body=None):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", None if body is None else json.dumps(body).encode(),
                                   {"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=120) as f:
            return json.load(f)

    def wait(self, version, most=900):
        """Seconds until this version answers and counts as working."""
        while time.time() - self.t < most:
            try:
                u = self.ask("/api/update")
                if u["version"] == version and (u["last"] or {}).get("state") != "trying":
                    self.ask("/api/state")
                    return time.time() - self.t
            except (OSError, ValueError):
                pass
            time.sleep(0.5)
        with open(self.log) as fh:
            sys.exit(f"Version {version} didn't start. What its window said:\n{fh.read()[-3000:]}")

    def stop(self):
        try:
            os.killpg(self.p.pid, signal.SIGTERM)
        except OSError:
            pass


OLDEST_MAC = {"arm64": 13, "x86_64": 14}       # as the README says


def check_macs():
    """Every library must have a build for the oldest macOS the README promises: the newest ones drop old systems."""
    with open(os.path.join(ROOT, "uv.lock"), "rb") as fh:
        packages = tomllib.load(fh)["package"]
    bad = []
    for p in packages:
        builds = [re.search(r"-macosx_(\d+)_\d+_(\w+)\.whl", w["url"]) for w in p.get("wheels", [])]
        pure = any(w["url"].endswith("-any.whl") for w in p.get("wheels", []))
        for chip, oldest in OLDEST_MAC.items():
            needs = [int(m[1]) for m in builds if m and m[2] in (chip, "universal2")]
            if needs and not pure and min(needs) > oldest:
                bad.append(f"{p['name']} {p['version']} needs macOS {min(needs)} ({chip})")
    if bad:
        sys.exit("Can't be installed on the oldest Macs: " + "; ".join(bad))


def check():
    """A new install, and an update of the version that is out now, with the ZIP in dist/."""
    check_macs()
    with open(os.path.join(DIST, "version.json")) as fh:
        info = json.load(fh)
    z, top, copies = os.path.join(DIST, NAME + ".zip"), tempfile.mkdtemp(prefix="release-check-"), []
    with open(z, "rb") as fh:
        if hashlib.sha256(fh.read()).hexdigest() != info["sha256"]:
            sys.exit("The ZIP isn't the one version.json describes. Build it again.")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=DIST))   # stands in for GitHub
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        new = os.path.join(top, "new")
        os.makedirs(new)
        copies.append(Copy(new, z, 8951, UV_CACHE_DIR=os.path.join(new, "cache"), UV_PYTHON_INSTALL_DIR=os.path.join(new, "python"),
                           UV_PYTHON_PREFERENCE="only-managed", MPLCONFIGDIR=os.path.join(new, "fonts")))
        first = copies[-1].wait(info["version"])
        print(f"New install: works, started after {first:.0f} seconds.", flush=True)

        old = os.path.join(top, "old")
        os.makedirs(old)
        sh("gh", "release", "download", "--pattern", NAME + ".zip", "--dir", old)
        with zipfile.ZipFile(os.path.join(old, NAME + ".zip")) as was:
            before = json.loads(was.read(f"{NAME}/files.json"))["version"]
        c = Copy(old, os.path.join(old, NAME + ".zip"), 8952, CELLPIPE_UPDATE_URL=f"http://127.0.0.1:{srv.server_port}")
        copies.append(c)
        c.wait(before)
        c.ask("/api/config", {"output": os.path.join(old, "mine")})
        if not c.ask("/api/update?now=1")["newer"]:
            sys.exit(f"Version {before} doesn't offer the update.")
        c.t = time.time()
        c.ask("/api/update", {})
        update = c.wait(info["version"])
        if c.ask("/api/state")["config"]["output"] != os.path.join(old, "mine"):
            sys.exit("The chosen folders were lost in the update.")
        print(f"Update from {before}: works, took {update:.0f} seconds, and the chosen folders were kept.", flush=True)
        for home in (new, old):
            with open(os.path.join(home, "opened.txt")) as fh:
                if len(fh.readlines()) != 1:
                    sys.exit("The page has to be opened exactly once.")
    finally:
        for c in copies:
            c.stop()
        srv.shutdown()
        shutil.rmtree(top, ignore_errors=True)
    with open(os.path.join(DIST, "checked.json"), "w") as fh:
        json.dump({"sha256": info["sha256"], "install_seconds": round(first), "update_seconds": round(update)}, fh)


# What may change after a review, or after the release tests, without doing them again: notes, and the version number.
NOTES = ("docs/reviews/", "docs/RELEASES.md", "README.md")
VERSION_ONLY = ("pyproject.toml", "uv.lock")
REVIEWED = re.compile(r"Reviewed commit ([0-9a-f]{7,40}): (passed|failed)\b")
RUN_TESTS = "Run:  .venv/bin/python tests/run.py release"


def git_ok(*cmd):
    return subprocess.run(["git", *cmd], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def changed_since(commit):
    """Files that changed between this commit and HEAD, other than notes and version lines."""
    out = []
    for f in sh("git", "diff", "--name-only", commit, "HEAD", out=True).splitlines():
        if f.startswith(NOTES[0]) or f in NOTES:
            continue
        if f in VERSION_ONLY:
            lines = [ln for ln in sh("git", "diff", "-U0", commit, "HEAD", "--", f, out=True).splitlines()
                     if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
            if all(re.fullmatch(r'[+-]version = "[^"]*"', ln) for ln in lines):
                continue
        out.append(f)
    return out


def covers(commit):
    """'' if what was tested or reviewed at this commit is still what HEAD has, else why not."""
    if not git_ok("cat-file", "-e", commit + "^{commit}") or not git_ok("merge-base", "--is-ancestor", commit, "HEAD"):
        return f"commit {commit[:7]} isn't in the history of this clone's HEAD"
    changed = changed_since(commit)
    return f"{', '.join(changed[:5])} changed after commit {commit[:7]}" if changed else ""


def read(path):
    try:
        with open(path) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def review(version):
    """'' if docs/reviews/<version>.md is committed, says passed, and the code is still what was reviewed; else why not."""
    path = f"docs/reviews/{version}.md"
    r = subprocess.run(["git", "show", f"HEAD:{path}"], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        return f"{path} isn't committed. A fresh review writes it from docs/reviews/TEMPLATE.md; commit it, then run this again."
    m = REVIEWED.match(r.stdout)
    if not m:
        return f"The first line of {path} must be  Reviewed commit <hash>: passed"
    if m[2] != "passed":
        return f"{path} says the review failed. Fix what it found, review again, then run this again."
    why = covers(m[1])
    if why:
        return f"The review isn't for this code: {why}. Review again and update {path}."
    text = re.sub(r"<!--.*?-->", "", r.stdout, flags=re.S)
    if re.search(r"(?m)^\s*- \[ \]", text):
        return f"{path} has steps that aren't ticked. Do them, tick them (- [x]), commit, then run this again."
    overview = re.search(r"(?ms)^## What this release contains\s*$(.*?)(?=^## |\Z)", text)
    if not overview or not overview[1].strip():
        return f"{path} needs the overview under  ## What this release contains. Write it, commit, then run this again."
    return ""


def gh_ready():
    try:
        return subprocess.run(["gh", "auth", "status"], cwd=ROOT, capture_output=True).returncode == 0
    except OSError:
        return False


def publish():
    info = read(os.path.join(DIST, "version.json"))
    if not info:
        sys.exit("Nothing is built. Run:  uv run --no-project python release.py X.Y.Z \"What's new\"")
    with zipfile.ZipFile(os.path.join(DIST, NAME + ".zip")) as z:
        built = json.loads(z.read(f"{NAME}/files.json"))["files"]
    for f, sha in built.items():       # the release must be exactly what's committed
        body = subprocess.run(["git", "show", f"HEAD:{f}"], cwd=ROOT, check=True, stdout=subprocess.PIPE).stdout
        if hashlib.sha256(body).hexdigest() != sha:
            sys.exit(f"{f} changed since the release was built. Build it again.")
    tested = read(os.path.join(DIST, "release-tests.json"))
    if tested.get("sha256") != info["sha256"] or not tested.get("commit"):
        sys.exit(f"The release tests haven't passed for this build. {RUN_TESTS}")
    why = covers(tested["commit"])
    if why:
        sys.exit(f"The release tests passed for another commit ({why}). {RUN_TESTS}")
    if read(os.path.join(DIST, "checked.json")).get("sha256") != info["sha256"]:
        sys.exit("This build hasn't been installed yet. Run:  uv run --no-project python release.py --check")
    why = review(info["version"])
    if why:
        sys.exit(why)
    if sh("git", "branch", "--show-current", out=True) != "main":
        sys.exit("Switch to main first.")
    if not gh_ready():
        sys.exit("The gh tool isn't logged in to GitHub, so the release can't be made. Run:  gh auth login")
    tag, head = "v" + info["version"], sh("git", "rev-parse", "HEAD", out=True)
    tagged = git_ok("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}")
    if tagged and sh("git", "rev-parse", f"{tag}^{{commit}}", out=True) != head:
        sys.exit(f"Tag {tag} is on another commit. Choose a new version.")
    # --no-verify: the pre-push hook's tests are a part of what passed above
    sh("git", "push", "--no-verify", "origin", "main")
    # a draft first, then the tag: the tag starts GitHub's tests, and their last step publishes this draft
    sh("gh", "release", "create", tag, os.path.join(DIST, NAME + ".zip"), os.path.join(DIST, "version.json"), "--draft",
       "--target", head, "--title", f"Version {info['version']}", "--notes", "\n".join(f"- {n}" for n in info["notes"]))
    if not tagged:
        sh("git", "tag", tag)
    sh("git", "push", "--no-verify", "origin", tag)
    print(f"Version {info['version']} is a draft on GitHub; nobody sees it yet. GitHub now runs its tests on {head[:7]} and "
          f"publishes it if they pass (about 10 minutes). To follow:  gh run list --workflow release.yml")


if __name__ == "__main__":
    check() if sys.argv[1:] == ["--check"] else publish() if sys.argv[1:] == ["--publish"] else prepare((sys.argv[1:] or [""])[0], sys.argv[2:])
