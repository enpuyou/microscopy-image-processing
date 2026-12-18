"""Run by .github/workflows/release.yml before it publishes a draft release: are the draft's files exactly the tagged commit?

    python3 .github/release_check.py FOLDER TAG

FOLDER has the draft's microscopy-image-processing.zip, thb-confocal-process.zip and version.json; the commit is the one checked out in the current folder (the tag's).
Exits with the reason if anything differs. Python's standard library only, so it runs before anything is installed."""
import hashlib
import io
import json
import os
import subprocess
import sys
import zipfile

NAME = "microscopy-image-processing"
OLD_NAME = "thb-confocal-process"      # for copies from before 1.6.2: must be the very same file


def committed(root):
    """{file: sha256} of what a release of this commit holds (git archive leaves out what .gitattributes says)."""
    raw = subprocess.run(["git", "archive", "--format=zip", "HEAD"], cwd=root, check=True, stdout=subprocess.PIPE).stdout
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        return {i.filename: hashlib.sha256(z.read(i)).hexdigest() for i in z.infolist() if not i.is_dir()}


def problems(folder, tag, root):
    """What is wrong with the draft's files, [] if nothing."""
    version = tag[1:] if tag.startswith("v") else tag
    try:
        with open(os.path.join(folder, "version.json")) as fh:
            info = json.load(fh)
        with open(os.path.join(folder, NAME + ".zip"), "rb") as fh:
            body = fh.read()
        with open(os.path.join(folder, OLD_NAME + ".zip"), "rb") as fh:
            same = fh.read() == body
    except (OSError, ValueError) as e:
        return [f"the draft's files can't be read: {e}"]
    bad = [] if same else [f"{OLD_NAME}.zip isn't the same file as {NAME}.zip"]
    if info.get("version") != version:
        bad.append(f"version.json says {info.get('version')}, the tag {tag}")
    if hashlib.sha256(body).hexdigest() != info.get("sha256"):
        bad.append("the ZIP isn't the one version.json describes")
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            listed = json.loads(z.read(f"{NAME}/files.json"))
            inside = {i.filename[len(NAME) + 1:]: hashlib.sha256(z.read(i)).hexdigest() for i in z.infolist()
                      if not i.is_dir() and i.filename != f"{NAME}/files.json"}
    except (zipfile.BadZipFile, KeyError, ValueError) as e:
        return bad + [f"the ZIP can't be read: {e}"]
    if listed.get("version") != version:
        bad.append(f"the ZIP's files.json says {listed.get('version')}, the tag {tag}")
    if inside != listed.get("files"):
        bad.append("the ZIP's files aren't the ones its files.json lists")
    want = committed(root)
    differ = sorted(set(want) ^ set(inside) | {f for f in set(want) & set(inside) if want[f] != inside[f]})
    if differ:
        bad.append(f"{len(differ)} files differ from the tagged commit: {', '.join(differ[:5])}")
    return bad


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    found = problems(sys.argv[1], sys.argv[2], os.getcwd())
    if found:
        sys.exit("Not published: " + "; ".join(found) + ".")
    print(f"The draft's files are exactly commit {subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True).stdout.strip()}.")
