"""Make a release that the app's Update button offers to everyone.

    uv run --no-project python release.py 1.1.0 "Legend can go on the side" "Plot titles are centered"
        sets the version, runs the tests, commits, and builds the two files in dist/. Nothing leaves
        this computer.
    uv run --no-project python release.py --check
        installs the built ZIP as a new user would (Start.command, nothing downloaded before), and updates
        the version that is out now to it with the Update button's way. Says how long each took.
    uv run --no-project python release.py --publish
        only after --check passed for exactly this ZIP: pushes the commit and tag, and publishes dist/ as a release on GitHub (needs the gh tool).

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
    print(f"Built version {version}: {len(files)} files in dist/. Now try it out with:  "
          "uv run --no-project python release.py --check")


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


def publish():
    with open(os.path.join(DIST, "version.json")) as fh:
        info = json.load(fh)
    try:
        with open(os.path.join(DIST, "checked.json")) as fh:
            passed = json.load(fh)["sha256"] == info["sha256"]
    except (OSError, ValueError, KeyError):
        passed = False
    if not passed:
        sys.exit("This build hasn't been installed yet. Run:  uv run --no-project python release.py --check")
    tag = "v" + info["version"]
    with zipfile.ZipFile(os.path.join(DIST, NAME + ".zip")) as z:
        built = json.loads(z.read(f"{NAME}/files.json"))["files"]
    for f, sha in built.items():       # the release must be exactly what's committed
        body = subprocess.run(["git", "show", f"HEAD:{f}"], cwd=ROOT, check=True, stdout=subprocess.PIPE).stdout
        if hashlib.sha256(body).hexdigest() != sha:
            sys.exit(f"{f} changed since the release was built. Build it again.")
    sh("git", "tag", tag)
    sh("git", "push", "origin", "main", tag)
    sh("gh", "release", "create", tag, os.path.join(DIST, NAME + ".zip"), os.path.join(DIST, "version.json"),
       "--title", f"Version {info['version']}", "--notes", "\n".join(f"- {n}" for n in info["notes"]))


if __name__ == "__main__":
    check() if sys.argv[1:] == ["--check"] else publish() if sys.argv[1:] == ["--publish"] else prepare((sys.argv[1:] or [""])[0], sys.argv[2:])
