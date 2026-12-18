"""Starts the app, and installs an update when the app asks for one (see cellpipe/updates.py).

Start.command and Start.bat run this. It uses only Python's standard library and runs outside the
app's .venv, so the app's files and libraries can be replaced while it waits.

An update keeps a copy of the old files in .update/old until the next update. If the new version
doesn't start, the old files are put back and the old version starts again.
"""
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
RESTART = 75
MANIFEST = "files.json"


def read(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def put(root, state):
    f = os.path.join(root, ".update", "state.json")
    with open(f + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    os.replace(f + ".tmp", f)


def place(src, dest):
    """Copy next to the target, then swap it in, so a file is always either the old or the new one."""
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.copy(src, dest + ".tmp")
    os.replace(dest + ".tmp", dest)


def install(root=ROOT):
    """Replace the app's files with the checked download in .update/new. True if it was installed."""
    up = os.path.join(root, ".update")
    new, old = os.path.join(up, "new"), os.path.join(up, "old")
    man = read(os.path.join(new, MANIFEST))
    if not man:
        return False
    before = read(os.path.join(root, MANIFEST)) or {"files": {}, "version": None}
    paths = sorted(set(man["files"]) | set(before["files"]) | {MANIFEST})
    shutil.rmtree(old, ignore_errors=True)
    for p in paths:                                   # 1. copy every file that will change
        if os.path.isfile(os.path.join(root, p)):
            os.makedirs(os.path.dirname(os.path.join(old, p)), exist_ok=True)
            shutil.copy(os.path.join(root, p), os.path.join(old, p))
    put(root, {"from": before["version"], "to": man["version"], "state": "trying", "paths": paths})
    try:
        for p in paths:                               # 2. put in the new files; remove those it no longer has
            if p in man["files"] or p == MANIFEST:
                place(os.path.join(new, p), os.path.join(root, p))
            elif os.path.isfile(os.path.join(root, p)):
                os.remove(os.path.join(root, p))
    except OSError as e:
        print(f"The update couldn't be installed ({e}).", flush=True)
        undo(root)
        return False
    shutil.rmtree(new, ignore_errors=True)
    return True


def undo(root=ROOT):
    """Put the old version back if the last update never got the app running. True if it did."""
    s = read(os.path.join(root, ".update", "state.json"))
    if not s or s.get("state") != "trying":
        return False
    for p in s["paths"]:
        was, now = os.path.join(root, ".update", "old", p), os.path.join(root, p)
        if os.path.isfile(was):
            place(was, now)
        elif os.path.isfile(now):
            os.remove(now)
    shutil.rmtree(os.path.join(root, ".update", "new"), ignore_errors=True)
    put(root, {**s, "state": "failed"})
    return True


def run(args, root=ROOT):
    env = {**os.environ, "CELLPIPE_LAUNCHER": "1", "PYTHONUTF8": "1"}     # text files in UTF-8 on Windows too, whatever the scan names
    env.pop("VIRTUAL_ENV", None)
    if not os.path.isdir(os.path.join(root, ".venv")):
        print("Step 1 of 2: downloading the libraries the app needs, about 100 MB. Only this once.", flush=True)
    return subprocess.call([os.environ.get("UV") or "uv", "run", "app.py", *args], cwd=root, env=env)


def main(args, root=ROOT, run=run):
    if undo(root):
        print("The last update didn't finish, so the previous version was put back.", flush=True)
    while True:
        code = run(args, root)
        if code == RESTART:
            print("Installing the update...", flush=True)
            if install(root):
                print("Starting the new version...", flush=True)
        elif undo(root):
            print("The new version didn't start, so the previous version was put back. Starting it...", flush=True)
        else:
            return code
        args = [*[a for a in args if a != "--no-browser"], "--no-browser"]   # the open page reloads itself


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        pass
