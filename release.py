"""Make a release that the app's Update button offers to everyone.

    uv run --no-project python release.py 1.1.0 "Legend can go on the side" "Plot titles are centered"
        sets the version, runs the tests, commits, and builds the two files in dist/. Nothing leaves
        this computer.
    uv run --no-project python release.py --publish
        pushes the commit and tag, and publishes dist/ as a release on GitHub (needs the gh tool).

The notes are what people see under "What's new". See cellpipe/updates.py for how the app uses the files.
"""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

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
    print(f"Built version {version}: {len(files)} files in dist/. Publish it with:  "
          "uv run --no-project python release.py --publish")


def publish():
    with open(os.path.join(DIST, "version.json")) as fh:
        info = json.load(fh)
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
    publish() if sys.argv[1:] == ["--publish"] else prepare((sys.argv[1:] or [""])[0], sys.argv[2:])
