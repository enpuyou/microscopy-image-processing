"""Updating: the download is checked, files are swapped, and a version that doesn't start is undone."""
import hashlib
import io
import json
import os
import zipfile

import pytest

import start
from cellpipe import updates

NEED = {"app.py": "new app", "start.py": "new start", "pyproject.toml": "new project"}


def make_zip(files, version="9.0.0", manifest=None):
    b = io.BytesIO()
    man = {"version": version, "files": {f: hashlib.sha256(t if isinstance(t, bytes) else t.encode()).hexdigest() for f, t in files.items()}}
    man["files"].update(manifest or {})
    with zipfile.ZipFile(b, "w") as z:
        for f, t in files.items():
            i = zipfile.ZipInfo("app/" + f)
            i.external_attr = (0o755 if f.endswith(".command") else 0o644) << 16
            z.writestr(i, t)
        z.writestr("app/files.json", json.dumps(man))
    return b.getvalue()


@pytest.fixture
def copy(tmp_path, monkeypatch):
    """A made-up installed app, and a made-up GitHub: copy.release(files) publishes there."""
    for f, t in {"app.py": "old app", "gone.py": "dropped later", "app_config.json": "my folders",
                 ".venv/lib.py": "library", "mine.txt": "not the app's"}.items():
        os.makedirs(os.path.dirname(tmp_path / f), exist_ok=True)
        (tmp_path / f).write_text(t)
    (tmp_path / "files.json").write_text(json.dumps({"version": "1.0.0", "files": {"app.py": "", "gone.py": ""}}))
    web = {}
    monkeypatch.setattr(updates, "ROOT", str(tmp_path))
    monkeypatch.setattr(updates, "VERSION", "1.0.0")
    monkeypatch.setattr(updates, "_seen", {"at": 0.0, "info": None, "error": None})
    monkeypatch.setenv("CELLPIPE_LAUNCHER", "1")

    def get(name, timeout):
        if name not in web:
            raise OSError("offline")
        return web[name]
    monkeypatch.setattr(updates, "_get", get)

    def release(files, version="9.0.0", sha=None, history=None, **kw):
        web[updates.ZIP] = make_zip(files, version, **kw)
        web[updates.INFO] = json.dumps({"version": version, "notes": ["Better"], "sha256":
                                        sha or hashlib.sha256(web[updates.ZIP]).hexdigest(),
                                        **({"history": history} if history is not None else {})}).encode()
    tmp_path_release = type("Copy", (), {"dir": tmp_path, "release": staticmethod(release)})
    return tmp_path_release


def tree(d):
    return {os.path.relpath(os.path.join(r, f), d).replace(os.sep, "/"): open(os.path.join(r, f)).read()
            for r, _, fs in os.walk(d) for f in fs if ".update" not in r}


def test_versions_compare_as_numbers(copy):
    copy.release(NEED, "1.0.10")
    updates.VERSION = "1.0.9"
    assert updates.status()["newer"]
    updates.VERSION = "1.0.10"
    assert not updates.status()["newer"]


def test_a_copy_several_versions_behind_gets_what_is_new_in_each(copy):
    history = [{"version": v, "notes": [f"new in {v}"]} for v in ("1.2.0", "1.1.1", "1.1.0", "1.0.0", "0.9.0")]
    copy.release(NEED, "1.2.0", history=history[::-1])         # in any order: newest first comes out
    updates.VERSION = "1.0.0"
    s = updates.status()
    assert [v["version"] for v in s["versions"]] == ["1.2.0", "1.1.1", "1.1.0"]
    assert s["versions"][1]["notes"] == ["new in 1.1.1"] and s["notes"] == ["Better"]
    updates.VERSION = "1.1.1"
    assert [v["version"] for v in updates.status(now=True)["versions"]] == ["1.2.0"]


def test_a_release_without_history_shows_its_own_notes(copy):
    copy.release(NEED, "1.2.0")
    assert updates.status()["versions"] == [{"version": "1.2.0", "notes": ["Better"]}]
    copy.release(NEED, "1.3.0", history="not a list")
    assert updates.status(now=True)["versions"] == [{"version": "1.3.0", "notes": ["Better"]}]


def test_nothing_newer_lists_no_versions(copy):
    copy.release(NEED, "1.0.0", history=[{"version": "1.0.0", "notes": ["x"]}])
    assert updates.status()["versions"] == []


def test_offline_is_not_an_error_for_the_user(copy):
    s = updates.status()
    assert not s["newer"] and s["version"] == "1.0.0" and s["error"]


def test_update_replaces_the_app_and_nothing_else(copy):
    copy.release({**NEED, "web/x.js": "page", "Start.command": "go"})
    assert updates.download() == "9.0.0"
    assert (copy.dir / "app.py").read_text() == "old app"        # downloading alone changes nothing
    assert start.install(str(copy.dir))
    t = tree(copy.dir)
    assert t["app.py"] == "new app" and t["web/x.js"] == "page" and "gone.py" not in t
    assert (t["app_config.json"], t[".venv/lib.py"], t["mine.txt"]) == ("my folders", "library", "not the app's")
    assert json.loads(t["files.json"])["version"] == "9.0.0"
    if os.name == "posix":
        assert os.access(copy.dir / "Start.command", os.X_OK)


def test_version_that_does_not_start_is_undone(copy):
    copy.release({**NEED, "web/x.js": "page"})
    before, seen = tree(copy.dir), []
    updates.download()

    def run(args, root):       # asks to update, then the new version crashes, then the old one is stopped
        seen.append((open(os.path.join(root, "app.py")).read(), "--no-browser" in args))
        return [start.RESTART, 1, 0][len(seen) - 1]
    assert start.main([], str(copy.dir), run) == 0
    assert seen == [("old app", False), ("new app", True), ("old app", True)]
    assert tree(copy.dir) == before and updates.status()["last"]["state"] == "failed"


def test_version_that_starts_is_kept(copy):
    copy.release(NEED)
    updates.download()
    codes = iter([start.RESTART, 1])      # even if it stops with an error later

    def run(args, root):
        updates.confirm()
        return next(codes)
    start.main([], str(copy.dir), run)
    assert (copy.dir / "app.py").read_text() == "new app" and updates.status()["last"]["state"] == "done"


def test_interrupted_update_is_undone_at_the_next_start(copy):
    copy.release(NEED)
    before = tree(copy.dir)
    updates.download()
    start.install(str(copy.dir))
    start.main([], str(copy.dir), lambda args, root: 0)
    assert tree(copy.dir) == before


@pytest.mark.parametrize("bad", [dict(sha="0" * 64), dict(manifest={"app.py": "0" * 64}), dict(files={"app.py": "x"}),
                                 dict(files={**NEED, "app_config.json": "x"}), dict(files={**NEED, "../out.py": "x"})],
                         ids=["damaged", "file differs", "files missing", "user's file", "outside the folder"])
def test_bad_download_is_refused(copy, bad):
    copy.release(**{"files": NEED, **bad})
    before = tree(copy.dir)
    with pytest.raises(ValueError):
        updates.download()
    assert not start.install(str(copy.dir)) and tree(copy.dir) == before


def test_git_clone_does_not_update_itself(copy):
    copy.release(NEED)
    (copy.dir / ".git").mkdir()
    s = updates.status()
    assert s["clone"] and s["blocked"] and not s["newer"]


def test_a_git_clone_can_still_ask_for_the_newest_version(copy):
    copy.release(NEED)
    (copy.dir / ".git").mkdir()
    s = updates.status(now=True)
    assert s["newer"] and s["latest"] and s["blocked"]
