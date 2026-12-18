"""Updating the app from its releases on GitHub.

Each release has two files: the app as a ZIP (with files.json: every file in it and its checksum) and
version.json (the version number, what's new, the ZIP's checksum, and the history: what was new in each earlier version, so a
copy several versions behind lists everything it gets). The app reads version.json; if
it's newer and you click Update, the ZIP is downloaded to .update/new and checked here, and start.py
then swaps the files while the app isn't running. Nothing is sent to GitHub except the request itself.
"""
import hashlib
import http.client
import io
import json
import os
import shutil
import time
import tomllib
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = os.environ.get("CELLPIPE_UPDATE_URL") or \
    "https://github.com/enpuyou/microscopy-image-processing/releases/latest/download"
# Before 1.6.2 the app was "THB Confocal Process": copies from then ask the old address (GitHub forwards it) for
# thb-confocal-process.zip, so every release has that file too (release.py OLD_NAME).
ZIP, INFO, MANIFEST, STAGE = "microscopy-image-processing.zip", "version.json", "files.json", ".update"
RESTART = 75          # exit code that asks start.py to install the downloaded update
KEEP = (".venv", STAGE, ".git", "app_config.json", "scan_facts.json", "learned_brightness.json")   # never part of an update
_seen = {"at": 0.0, "info": None, "error": None}


def version(root=ROOT):
    with open(os.path.join(root, "pyproject.toml"), "rb") as fh:
        return tomllib.load(fh)["project"]["version"]


VERSION = version()


def number(v):
    return tuple(int(x) for x in str(v).split("."))


def can_update():
    """Why this copy can't update itself, or '' if it can."""
    if os.path.exists(os.path.join(ROOT, ".git")):
        return "This is a git clone: update it with git pull."
    if not os.environ.get("CELLPIPE_LAUNCHER"):
        return "To update, start the app with Start.command (Mac) or Start.bat (Windows)."
    return ""


def _get(name, timeout):
    req = urllib.request.Request(f"{URL}/{name}", headers={"User-Agent": "microscopy-image-processing"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def check(now=False):
    """The newest release, looked up at most once an hour (or when asked)."""
    wait = 300 if _seen["error"] else 3600
    if now or time.time() - _seen["at"] > wait:
        try:
            info = json.loads(_get(INFO, 6))
            number(info["version"]), info["sha256"]
            _seen.update(at=time.time(), info=info, error=None)
        except Exception as e:  # offline, or no release: the app works without it
            _seen.update(at=time.time(), error=f"{type(e).__name__}: {e}")
    return _seen["info"]


def missed(info, since=None):
    """[{version, notes}] of every version newer than since (this copy's), newest first: from version.json's history,
    or only the newest version's notes if it has none (a release from before there was a history)."""
    since = number(since or VERSION)
    try:
        got = [{"version": str(h["version"]), "notes": [str(n) for n in h.get("notes") or []]}
               for h in info.get("history") or [] if number(h["version"]) > since]
    except (TypeError, ValueError, KeyError, AttributeError):
        got = []
    if not any(h["version"] == info["version"] for h in got):
        got.insert(0, {"version": info["version"], "notes": list(info.get("notes") or [])})
    once = {h["version"]: h for h in reversed(got)}        # a version listed twice: its first entry
    return sorted(once.values(), key=lambda h: number(h["version"]), reverse=True)


def status(now=False):
    why, clone = can_update(), os.path.exists(os.path.join(ROOT, ".git"))
    info = None if clone and not now else check(now)     # a clone isn't updated here, but can still ask
    newer = bool(info) and number(info["version"]) > number(VERSION)
    return {"version": VERSION, "newer": newer, "latest": info["version"] if info else None,
            "notes": info.get("notes", []) if newer else [], "versions": missed(info) if newer else [], "blocked": why, "clone": clone,
            "error": None if clone and not now else _seen["error"], "last": _state()}


def safe(path):
    """A path an update may write: relative, inside the app folder, and not the user's own files."""
    parts = path.split("/")
    return bool(path) and "\\" not in path and ":" not in path and not path.startswith("/") \
        and not any(p in ("", ".", "..") for p in parts) and parts[0] not in KEEP


def download():
    """Download the newest release into .update/new and check every file. Raises ValueError if
    anything is missing or different; the app's own files aren't touched here."""
    info = check(now=True)
    if _seen["error"] or not info:
        raise ValueError("Couldn't reach GitHub. Check the internet connection and try again.")
    if number(info["version"]) <= number(VERSION):
        raise ValueError("This is already the newest version.")
    try:
        data = _get(ZIP, 60)
    except (OSError, http.client.HTTPException):     # also when it stops in the middle
        raise ValueError("The download didn't finish. Nothing was changed; try again.")
    bad = ValueError("The download wasn't complete. Nothing was changed; try again.")
    if hashlib.sha256(data).hexdigest() != info["sha256"]:
        raise bad
    new = os.path.join(ROOT, STAGE, "new")
    shutil.rmtree(new, ignore_errors=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        top = next(n for n in z.namelist() if n.endswith("/" + MANIFEST) and n.count("/") == 1)[:-len(MANIFEST)]
        man = json.loads(z.read(top + MANIFEST))
        if man["version"] != info["version"] or not {"app.py", "start.py", "pyproject.toml"} <= set(man["files"]):
            raise bad
        for path, sha in man["files"].items():
            if not safe(path):
                raise bad
            body = z.read(top + path)
            if hashlib.sha256(body).hexdigest() != sha:
                raise bad
            f = os.path.join(new, *path.split("/"))
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f, "wb") as fh:
                fh.write(body)
            mode = z.getinfo(top + path).external_attr >> 16
            os.chmod(f, 0o755 if mode & 0o100 else 0o644)    # Start.command must stay runnable
    with open(os.path.join(new, MANIFEST), "w", encoding="utf-8") as fh:        # last: start.py only installs a complete download
        json.dump(man, fh, indent=1)
    return info["version"]


def _state():
    """The last update: {from, to, state}, state 'trying' (just installed), 'done' or 'failed'."""
    try:
        with open(os.path.join(ROOT, STAGE, "state.json")) as fh:
            s = json.load(fh)
        return {k: s.get(k) for k in ("from", "to", "state")}
    except (OSError, ValueError):
        return None


def trying():
    return (_state() or {}).get("state") == "trying"


def confirm():
    """Called once the app is up: the update works, so start.py won't put the old version back."""
    if trying():
        f = os.path.join(ROOT, STAGE, "state.json")
        with open(f) as fh:
            s = json.load(fh)
        with open(f + ".tmp", "w", encoding="utf-8") as fh:
            json.dump({**s, "state": "done"}, fh)
        os.replace(f + ".tmp", f)
