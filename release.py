"""Make a release that the app's Update button offers to everyone.

    uv run --no-project python release.py --kind 1.1.0
        says what kind of release 1.1.0 is (patch, minor or major, from the last tag vX.Y.Z) and whether the changes
        since that tag look bigger than a patch. Changes nothing.
    uv run --no-project python release.py 1.1.0 "Legend can go on the side" "Plot titles are centered"
        sets the version, runs the tests, commits, and builds the two files in dist/. Nothing leaves
        this computer. The version must be the next patch (X.Y.Z+1), minor (X.Y+1.0) or major (X+1.0.0) of the last tag.
    uv run --no-project python release.py --check-commit
        builds the commit checked out (without notes), then --check: what GitHub runs on Windows for a release tag.
    uv run --no-project python release.py --check
        installs the built ZIP as a new user would (Start.command, or Start.bat on Windows, nothing downloaded before), and
        updates the version that is out now to it with the Update button's way. Says how long each took. On a Mac it also
        opens the app in Applications, on Windows the Start menu entry. GitHub runs it on Windows for every release tag.
    .venv/bin/python tests/run.py release
        the tests the kind of release needs (a patch: those of the files changed since the last tag; a minor or major:
        every test, the end-to-end ones too, Safari), then --check; records in dist/release-tests.json that they passed
        for this commit and ZIP, and which level ran.
    uv run --no-project python release.py --publish
        refuses unless: the ZIP is exactly what's committed, tests/run.py release (at the level the kind needs) and --check
        passed for it, docs/reviews/<version>.md (optional for a patch; with a "## Major" section for a major) is committed
        and nothing but notes and tests changed since the commit it reviewed, and gh is logged in. Then pushes main, makes a
        DRAFT release with dist/ (the app's Update button doesn't see drafts), and pushes the tag. GitHub then runs its tests on the
        tag (.github/workflows/release.yml, or the ci.yml run of the push to main, if it passed) and publishes the draft only if they pass and the draft is exactly that commit.

The notes are what people see under "What's new"; version.json also has those of every published release before (read
with gh, so building needs GitHub), for copies that are several versions behind. See cellpipe/updates.py for how the app uses the files.
"""
import hashlib
import io
import json
import os
import plistlib
import re
import shlex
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
NAME = "microscopy-image-processing"
OLD_NAME = "thb-confocal-process"      # the ZIP copies from before 1.6.2 ask for: every release has it too


def sh(*cmd, out=False):
    r = subprocess.run(cmd, cwd=ROOT, check=True, stdout=subprocess.PIPE if out else None)
    return r.stdout.decode().strip() if out else None


HISTORY = 40      # versions in version.json's history: what's new since a copy's version, for copies that are far behind


def published(version):
    """[{version, notes}] of every published release older than this version, newest first, from GitHub (the notes are
    the "- " lines of each release's text). Stops if GitHub can't be asked: a release with half its history would
    show people who are behind only part of what they get."""
    try:
        r = subprocess.run(["gh", "api", "repos/{owner}/{repo}/releases?per_page=100"], cwd=ROOT, capture_output=True, text=True)
        out = json.loads(r.stdout) if r.returncode == 0 else None
    except (OSError, ValueError):
        out = None
    if not isinstance(out, list):
        sys.exit("Couldn't read the published releases with gh (each version.json lists what's new in every earlier version). "
                 "Check the internet and  gh auth status, then try again.")
    past = {}
    for rel in out:
        m = re.fullmatch(r"v(\d+\.\d+\.\d+)", rel.get("tag_name") or "")
        if not m or rel.get("draft") or rel.get("prerelease") or numbers(m[1]) >= numbers(version):
            continue
        past[m[1]] = [ln[2:].strip() for ln in (rel.get("body") or "").splitlines() if ln.startswith("- ") and ln[2:].strip()]
    return [{"version": v, "notes": past[v]} for v in sorted(past, key=numbers, reverse=True)]


def build(version, notes, dist=DIST, ref="HEAD", past=None):
    """dist/microscopy-image-processing.zip (the app plus files.json), the same as thb-confocal-process.zip for copies
    from before 1.6.2, and dist/version.json: the version, its notes, the ZIP's checksum, and the history (this version and
    the published ones before it, newest first; past, or asked from GitHub). "notes" stays: copies made before there was a history read only it."""
    if past is None:
        past = published(version)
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
    shutil.copyfile(path, os.path.join(dist, OLD_NAME + ".zip"))
    with open(path, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    with open(os.path.join(dist, "version.json"), "w") as fh:
        json.dump({"version": version, "notes": list(notes), "sha256": sha,
                   "history": ([{"version": version, "notes": list(notes)}] + list(past))[:HISTORY]}, fh, indent=1)
    return files


def numbers(version):
    return tuple(map(int, version.split(".")))


def last_release(version):
    """The version of the last tag vX.Y.Z before this one in HEAD's history, or None if there is none."""
    r = subprocess.run(["git", "describe", "--tags", "--abbrev=0", "--match", "v[0-9]*", "--exclude", f"v{version}", "HEAD"],
                       cwd=ROOT, capture_output=True, text=True)
    last = r.stdout.strip()[1:]
    return last if r.returncode == 0 and re.fullmatch(r"\d+\.\d+\.\d+", last) else None


def kind(version, last):
    """('patch', 'minor' or 'major', '') for a version that follows the last release, else (None, why not).
    With no release before it, a version counts as a minor: everything is tested, and there is nothing to migrate from."""
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        return None, f"{version!r} isn't a version like 1.6.1."
    if last is None:
        return "minor", ""
    x, y, z = numbers(last)
    nxt = {"patch": f"{x}.{y}.{z + 1}", "minor": f"{x}.{y + 1}.0", "major": f"{x + 1}.0.0"}
    for k, v in nxt.items():
        if version == v:
            return k, ""
    return None, (f"{version} doesn't follow the last release {last}: choose {nxt['patch']} (patch), {nxt['minor']} (minor) "
                  f"or {nxt['major']} (major).")


def kind_of(version):
    """(kind, last release, why not) for this version, from the last tag."""
    last = last_release(version)
    k, why = kind(version, last)
    return k, last, why


SHIPPED_CODE = ("app.py", "start.py", "process.py", "cellpipe/", "web/", "Start.")
BIG = 400          # changed lines of the app's code above which a release isn't a patch any more
RESULT_NAMES = re.compile(r"""run_info|["'][\w.-]*\.(?:csv|json|tif|xlsx)["']""")


def bigger_than_patch(last):
    """Why the changes since the tag v<last> look bigger than a patch ([] if they don't). A patch fixes things; new files in
    cellpipe/, new endpoints, other result file names or run_info.json, or a large change are a minor."""
    tag, why = f"v{last}", []
    new = sh("git", "diff", "--name-only", "--diff-filter=A", tag, "HEAD", "--", "cellpipe/", out=True).split()
    if new:
        why.append("new files in cellpipe/ (" + ", ".join(new) + ")")
    api = re.compile(r'"(/api/[\w/.-]*)"')
    was = subprocess.run(["git", "show", f"{tag}:app.py"], cwd=ROOT, capture_output=True, text=True).stdout
    added = sorted(set(api.findall(sh("git", "show", "HEAD:app.py", out=True))) - set(api.findall(was)))
    if added:
        why.append("new endpoints (" + ", ".join(added) + ")")
    lines = [ln[1:].strip() for ln in sh("git", "diff", "-U0", tag, "HEAD", "--", "cellpipe/", "app.py", out=True).splitlines()
             if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
    if any(RESULT_NAMES.search(ln) for ln in lines if not ln.startswith("#")):
        why.append("lines naming result files or run_info.json changed")
    n = 0
    for row in sh("git", "diff", "--numstat", tag, "HEAD", out=True).splitlines():
        plus, minus, f = row.split("\t", 2)
        if f.startswith(SHIPPED_CODE) and not f.startswith("web/fonts/") and plus != "-":
            n += int(plus) + int(minus)
    if n > BIG:
        why.append(f"{n} lines of the app's code changed")
    return why


def advice(version):
    """What kind this version is, in a line, and a warning if a patch looks bigger than one. Exits if it doesn't follow."""
    k, last, why = kind_of(version)
    if not k:
        sys.exit(why)
    says = f"Version {version} is a {k} release" + (f" after {last}." if last else " (the first).")
    big = bigger_than_patch(last) if k == "patch" else []
    if big:
        x, y, _ = numbers(last)
        says += (f"\nBut since v{last}: {'; '.join(big)}. A patch is for fixes; this looks like a minor ({x}.{y + 1}.0), "
                 "which gets every test and a review. You decide.")
    return k, says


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
    k, says = advice(version)
    print(says, flush=True)
    past = published(version)       # before anything changes: without it there is no release
    p = os.path.join(ROOT, "pyproject.toml")
    with open(p) as fh:
        s = fh.read()
    with open(p, "w") as fh:
        fh.write(re.sub(r'(?m)^version = ".*"', f'version = "{version}"', s, count=1))
    sh("uv", "lock", "--quiet")
    # no tests here: tests/run.py release runs those the kind needs right after
    if sh("git", "status", "--porcelain", out=True):
        sh("git", "commit", "-qam", f"Version {version}")
    files = build(version, notes, past=past)
    print(f"Built version {version}: {len(files)} files in dist/.\n{says}\nNow run the tests a {k} release needs, a new install "
          "and the update with:  .venv/bin/python tests/run.py release")


def uv_dir(*what):
    """Where uv keeps its downloads (cache) or its Pythons (python dir) for this user, so a copy with another HOME reuses them."""
    return subprocess.run(["uv", *what], capture_output=True, text=True, check=True).stdout.strip()


APP_NAME = "Microscopy Image Processing"       # the app in Applications that a copy makes on a Mac (cellpipe/launcher.py)


WINDOWS = os.name == "nt"


class Copy:
    """One unpacked copy of the app, started with Start.command (Start.bat on Windows). No page is opened: what the app
    would open is noted. Its home folder is a temporary one (home/home), so the app it makes in Applications (or the Start
    menu entry) and its log stay there."""

    def __init__(self, home, zipped, port, **env):
        self.port, self.log, self.home = port, os.path.join(home, "log.txt"), os.path.join(home, "home")
        os.makedirs(self.home)
        with zipfile.ZipFile(zipped) as z:
            z.extractall(home)
            self.app = os.path.join(home, z.namelist()[0].split("/")[0])        # the folder it unpacks to, of either name
            for i in z.infolist():
                os.chmod(os.path.join(home, i.filename), (i.external_attr >> 16) & 0o777 or 0o644)
        if WINDOWS:     # Python's webbrowser runs it with the page's address; one line per page opened
            shown = os.path.join(home, "browser.bat")
            with open(shown, "w", encoding="utf-8") as fh:
                fh.write(f'@echo %~1>> "{home}\\opened.txt"\n')
        else:
            shown = os.path.join(home, "browser.sh")
            with open(shown, "w", encoding="utf-8") as fh:
                fh.write(f'#!/bin/bash\necho "$1" >> "{home}/opened.txt"\n')
            os.chmod(shown, 0o755)
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("UV", "VIRTUAL", "CELLPIPE", "PYTHON"))}
        uv = os.path.dirname(shutil.which("uv") or "")
        self.env = {**clean, "HOME": self.home, "PATH": f"{uv}{os.pathsep}{clean.get('PATH', '')}", "BROWSER": shown, "CELLPIPE_PORT": str(port),
                    "CELLPIPE_MAC_APPS": os.path.join(self.home, "Applications"),      # never the real /Applications
                    "CELLPIPE_WIN_MENU": os.path.join(self.home, "Start Menu"),         # never the real Start menu
                    "CELLPIPE_WIN_DATA": os.path.join(self.home, "AppData", APP_NAME),
                    "CELLPIPE_RESULTS_HOME": os.path.join(home, "results"), "UV_CACHE_DIR": uv_dir("cache", "dir"),
                    "UV_PYTHON_INSTALL_DIR": uv_dir("python", "dir"), **env}
        self.t = time.time()
        start = ["cmd", "/c", os.path.join(self.app, "Start.bat")] if WINDOWS else [os.path.join(self.app, "Start.command")]
        self.p = subprocess.Popen(start, cwd=os.path.abspath(os.sep), stdin=subprocess.DEVNULL, stdout=open(self.log, "w"),
                                  stderr=subprocess.STDOUT, env=self.env, **apart())
        self.others = []

    def made(self):
        """The app this copy made in Applications, checked: ours, with its icon, and starting this copy. Exits if not."""
        app = os.path.join(self.home, "Applications", APP_NAME + ".app")
        try:
            with open(os.path.join(app, "Contents", "Info.plist"), "rb") as fh:
                plist = plistlib.load(fh)
            with open(os.path.join(app, "Contents", "MacOS", plist["CFBundleExecutable"])) as fh:
                script = fh.read()
        except (OSError, ValueError, KeyError) as e:
            sys.exit(f"The app in Applications wasn't made ({e}).")
        if not plist["CFBundleIdentifier"].endswith(".launcher") or not os.path.isfile(os.path.join(app, "Contents", "Resources", "AppIcon.icns")) \
                or f"FOLDER={shlex.quote(self.app)}\n" not in script:
            sys.exit("The app in Applications isn't right: " + json.dumps(plist))
        return os.path.join(app, "Contents", "MacOS", plist["CFBundleExecutable"])

    def launch(self, script):
        """Open the app in Applications as Finder would (its script, with this copy's home), and wait until it has finished."""
        self.t = time.time()
        p = subprocess.Popen(script if isinstance(script, list) else [script], cwd=os.path.abspath(os.sep), stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=self.env, **apart())
        self.others.append(p.pid)       # what it started keeps its process group
        if p.wait(60):
            sys.exit("The app in Applications didn't start the app.")

    def quit(self):
        """Quit from the page, then wait until the app has stopped."""
        self.ask("/api/quit", {})
        for _ in range(100):
            try:
                self.ask("/api/who")
            except (OSError, ValueError):
                return
            time.sleep(0.2)
        sys.exit("Quit didn't stop the app.")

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
        for pid in [self.p.pid, *self.others]:
            try:
                if WINDOWS:     # the process and all it started
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)
                else:
                    os.killpg(pid, signal.SIGTERM)
            except OSError:
                pass
        if WINDOWS:     # the app started from the Start menu entry has no parent here: stopped by its port
            try:
                self.ask("/api/quit", {"force": True})
            except (OSError, ValueError):
                pass

    def start_menu(self):
        """The Start menu entry this copy made, checked: there, ours, and starting this copy. Returns how to open it as the
        shortcut does (wscript.exe and the script). Exits if not."""
        menu, data = os.path.join(self.home, "Start Menu"), os.path.join(self.home, "AppData", APP_NAME)
        script = os.path.join(data, "start.vbs")
        try:
            with open(script, encoding="utf-8") as fh:
                text = fh.read()
        except OSError as e:
            sys.exit(f"The Start menu entry wasn't made ({e}).")
        if not os.path.isfile(os.path.join(menu, APP_NAME + ".lnk")) or not os.path.isfile(os.path.join(data, "icon.ico")) \
                or f'folder = "{self.app}"' not in text:
            sys.exit("The Start menu entry isn't right: " + ", ".join(os.listdir(menu) if os.path.isdir(menu) else []))
        return [os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "wscript.exe"), script]


def apart():
    """Popen's options for a process of its own, stopped with all it starts."""
    return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}


def check_app(n, version):
    """The app a new install made in Applications (Mac): it starts the app once Quit stopped the one Start.command started,
    opens only the page when the app runs, and logs to ~/Library/Logs."""
    app = n.start_menu() if WINDOWS else n.made()
    n.quit()
    if n.p.wait(30):
        sys.exit(f"{'Start.bat' if WINDOWS else 'Start.command'} didn't end cleanly after Quit.")
    n.launch(app)
    n.wait(version)
    n.launch(app)           # running already: only the page opens
    log = os.path.join(n.home, "AppData", APP_NAME, "app.log") if WINDOWS else os.path.join(n.home, "Library", "Logs", APP_NAME, "app.log")
    if not os.path.isfile(log):
        sys.exit(f"The {'Start menu entry' if WINDOWS else 'app in Applications'} wrote no log.")
    n.quit()
    print(f"The {'Start menu entry' if WINDOWS else 'app in Applications'}: made, starts the app, opens the page when it runs; "
          "Quit stops it.", flush=True)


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
    # the real path: /var is /private/var on a Mac, and the app writes its real folder into the app in Applications
    z, top, copies = os.path.join(DIST, NAME + ".zip"), os.path.realpath(tempfile.mkdtemp(prefix="release-check-")), []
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
        if sys.platform == "darwin" or WINDOWS:
            check_app(copies[-1], info["version"])

        old = os.path.join(top, "old")
        os.makedirs(old)
        sh("gh", "release", "download", "--pattern", OLD_NAME + ".zip", "--dir", old)    # every release has it
        with zipfile.ZipFile(os.path.join(old, OLD_NAME + ".zip")) as was:
            top = next(n for n in was.namelist() if n.endswith("/files.json") and n.count("/") == 1)
            before = json.loads(was.read(top))["version"]
        c = Copy(old, os.path.join(old, OLD_NAME + ".zip"), 8952, CELLPIPE_UPDATE_URL=f"http://127.0.0.1:{srv.server_port}")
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
        if sys.platform == "darwin":
            c.made()
            print("After the update, the app in Applications was made too.", flush=True)
        elif WINDOWS and c.ask("/api/state").get("launcher"):      # versions before 1.11 make no Start menu entry
            c.start_menu()
            print("After the update, the Start menu entry was made too.", flush=True)
        # the page opens once per start: the new copy started three times (Start.command, the app in Applications twice)
        for home, times in ((new, 3 if sys.platform == "darwin" or WINDOWS else 1), (old, 1)):
            with open(os.path.join(home, "opened.txt")) as fh:
                if len(fh.readlines()) != times:
                    sys.exit(f"The page has to be opened exactly {times} times.")
    finally:
        for c in copies:
            c.stop()
        srv.shutdown()
        shutil.rmtree(top, ignore_errors=True)
    with open(os.path.join(DIST, "checked.json"), "w") as fh:
        json.dump({"sha256": info["sha256"], "install_seconds": round(first), "update_seconds": round(update)}, fh)


def check_commit():
    """--check for the commit checked out, built here: what GitHub runs on Windows for a release tag (release.yml). The
    notes and history are left out (they need GitHub's list of releases and change nothing in the app)."""
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as fh:
        version = tomllib.load(fh)["project"]["version"]
    build(version, [], past=[])
    check()


# What may change after a review, or after the release tests, without doing them again: notes, and the version number.
NOTES = ("docs/reviews/", "docs/RELEASES.md", "README.md")
# also after a review (not after the release tests): the tests it asked for. They aren't shipped, and the release tests
# run them before --publish accepts the commit.
AFTER_REVIEW = ("tests/",)
VERSION_ONLY = ("pyproject.toml", "uv.lock")
REVIEWED = re.compile(r"Reviewed commit ([0-9a-f]{7,40}): (passed|failed)\b")
RUN_TESTS = "Run:  .venv/bin/python tests/run.py release"
# the levels of tests/run.py release each kind accepts: "patch" (the tests of what changed since the last tag) or "full"
LEVELS = {"patch": ("patch", "full"), "minor": ("full",), "major": ("full",)}
MAJOR = re.compile(r"(?ms)^## Major\b[^\n]*$(.*?)(?=^## |\Z)")


def git_ok(*cmd):
    return subprocess.run(["git", *cmd], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def changed_since(commit, allowed=()):
    """Files that changed between this commit and HEAD, other than notes, version lines and those under allowed."""
    out = []
    for f in sh("git", "diff", "--name-only", commit, "HEAD", out=True).splitlines():
        if f.startswith(NOTES[0]) or f in NOTES or f.startswith(allowed):
            continue
        if f in VERSION_ONLY:
            lines = [ln for ln in sh("git", "diff", "-U0", commit, "HEAD", "--", f, out=True).splitlines()
                     if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
            if all(re.fullmatch(r'[+-]version = "[^"]*"', ln) for ln in lines):
                continue
        out.append(f)
    return out


def covers(commit, allowed=()):
    """'' if what was tested or reviewed at this commit is still what HEAD has, else why not."""
    if not git_ok("cat-file", "-e", commit + "^{commit}") or not git_ok("merge-base", "--is-ancestor", commit, "HEAD"):
        return f"commit {commit[:7]} isn't in the history of this clone's HEAD"
    changed = changed_since(commit, allowed)
    return f"{', '.join(changed[:5])} changed after commit {commit[:7]}" if changed else ""


def read(path):
    try:
        with open(path) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def review(version, k="minor"):
    """'' if docs/reviews/<version>.md is committed, says passed, and the code is still what was reviewed; else why not.
    A patch needs none (its tests suffice), but one that is there must be right. A major needs the "## Major" section too;
    for the others that section is left out of the check."""
    path = f"docs/reviews/{version}.md"
    r = subprocess.run(["git", "show", f"HEAD:{path}"], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        if k == "patch":
            return ""
        return f"{path} isn't committed. A fresh review writes it from docs/reviews/TEMPLATE.md; commit it, then run this again."
    m = REVIEWED.match(r.stdout)
    if not m:
        return f"The first line of {path} must be  Reviewed commit <hash>: passed"
    if m[2] != "passed":
        return f"{path} says the review failed. Fix what it found, review again, then run this again."
    why = covers(m[1], AFTER_REVIEW)
    if why:
        return f"The review isn't for this code: {why}. Review again and update {path}."
    text = re.sub(r"<!--.*?-->", "", r.stdout, flags=re.S)
    major = MAJOR.search(text)
    if k == "major" and (not major or not re.search(r"(?m)^\s*- \[[ x]\]", major[1])):
        return (f"Version {version} is a major release: {path} needs the section  ## Major  of docs/reviews/TEMPLATE.md, "
                "with its steps done and ticked. Add it, commit, then run this again.")
    if k != "major" and major:
        text = text.replace(major[0], "")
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
    k, last, why = kind_of(info["version"])
    if not k:
        sys.exit(why)
    tested = read(os.path.join(DIST, "release-tests.json"))
    if tested.get("sha256") != info["sha256"] or not tested.get("commit"):
        sys.exit(f"The release tests haven't passed for this build. {RUN_TESTS}")
    why = covers(tested["commit"])
    if why:
        sys.exit(f"The release tests passed for another commit ({why}). {RUN_TESTS}")
    if tested.get("level") not in LEVELS[k]:
        sys.exit(f"Version {info['version']} is a {k} release and needs the full release tests, but the {tested.get('level') or 'unknown'} "
                 f"level ran. {RUN_TESTS} --full")
    if read(os.path.join(DIST, "checked.json")).get("sha256") != info["sha256"]:
        sys.exit("This build hasn't been installed yet. Run:  uv run --no-project python release.py --check")
    why = review(info["version"], k)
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
    sh("gh", "release", "create", tag, os.path.join(DIST, NAME + ".zip"), os.path.join(DIST, OLD_NAME + ".zip"), os.path.join(DIST, "version.json"), "--draft",
       "--target", head, "--title", f"Version {info['version']}", "--notes", "\n".join(f"- {n}" for n in info["notes"]))
    if not tagged:
        sh("git", "tag", tag)
    sh("git", "push", "--no-verify", "origin", tag)
    print(f"Version {info['version']} is a draft on GitHub; nobody sees it yet. GitHub now runs its tests on {head[:7]} and "
          f"publishes it if they pass (about 10 minutes). To follow:  gh run list --workflow release.yml")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--kind"] and len(sys.argv) == 3:
        print(advice(sys.argv[2])[1])
    else:
        check() if sys.argv[1:] == ["--check"] else check_commit() if sys.argv[1:] == ["--check-commit"] else publish() if sys.argv[1:] == ["--publish"] else prepare((sys.argv[1:] or [""])[0], sys.argv[2:])
