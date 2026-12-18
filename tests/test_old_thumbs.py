"""Results from before 1.6 have small copies in images/thumbs/: they go to the cache once, and never again."""
import json
import os
import time

import pytest
from PIL import Image

from cellpipe import old_thumbs, thumbs


@pytest.fixture
def cache(monkeypatch, tmp_path):
    monkeypatch.setenv("CELLPIPE_CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr(old_thumbs, "_done", None)
    return tmp_path / "cache"


def pic(path, when=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.new("RGB", (8, 8)).save(path)
    if when:
        os.utime(path, (when, when))
    return str(path)


def results(tmp_path):
    """A saved folder (names now) and a working copy from before 1.6 (old names), both with thumbs."""
    r = tmp_path / "results"
    a, b = r / "A", r / ".cellpipe_work" / "B"
    past = time.time() - 100
    for d, name in ((a, "X"), (b, "Y")):
        (d / "images" / "thumbs").mkdir(parents=True)
        (d / "summary.csv").write_text(f"file\n{name}\n")
    (a / "run_info.json").write_text(json.dumps({"file_names": 2, "files": ["summary.csv", "images/X_composite.png", "images/thumbs/X.jpg",
                                                                            "images/thumbs/X_TD.jpg", "images/thumbs/notes.txt"]}))
    (b / "run_info.json").write_text(json.dumps({}))
    pictures = {"X": pic(a / "images" / "X_composite.png", past), "X_outlines": pic(a / "images" / "X_outlines.png", past),
                "Y": pic(b / "images" / "Y.png", past)}
    for f in ("X.jpg", "X_outlines.jpg", "X_TD.jpg", "Other.jpg"):
        pic(a / "images" / "thumbs" / f)
    (a / "images" / "thumbs" / "notes.txt").write_text("mine")
    pic(b / "images" / "thumbs" / "Y.jpg")
    (r / "Scans.nd2").write_text("scan")
    return str(r), pictures


def test_old_thumbs_move_to_the_cache_once(cache, tmp_path, monkeypatch):
    r, pictures = results(tmp_path)
    assert not old_thumbs.is_done(r)
    assert old_thumbs.migrate_old_thumbs(r) == 3
    for p in pictures.values():
        assert os.path.isfile(thumbs.path_for(r, p))                 # where the app looks for the thumb of that picture
    a = os.path.join(r, "A", "images", "thumbs")
    assert sorted(os.listdir(a)) == ["Other.jpg", "notes.txt"]       # not the app's: stays; X_TD.jpg had no picture
    assert not os.path.exists(os.path.join(r, ".cellpipe_work", "B", "images", "thumbs"))
    info = json.load(open(os.path.join(r, "A", "run_info.json")))
    assert info["files"] == ["summary.csv", "images/X_composite.png", "images/thumbs/notes.txt"] and info["file_names"] == 2
    assert open(os.path.join(r, "Scans.nd2")).read() == "scan"
    # never again, also after a restart: one look at the list, no folder opened
    monkeypatch.setattr(old_thumbs, "_done", None)
    for f in ("scandir", "listdir", "walk"):
        monkeypatch.setattr(old_thumbs.os, f, lambda *a, **k: pytest.fail("a folder was looked at again"))
    assert old_thumbs.is_done(r) and old_thumbs.migrate_old_thumbs(r) is None


def test_a_new_results_folder_is_done_from_the_start(cache, tmp_path, monkeypatch):
    r = tmp_path / "new results"
    r.mkdir()
    assert old_thumbs.migrate_old_thumbs(str(r)) == 0 and old_thumbs.is_done(str(r))
    pic(r / "A" / "images" / "thumbs" / "X.jpg")       # whatever comes later is not looked for
    monkeypatch.setattr(old_thumbs.os, "scandir", lambda *a: pytest.fail("scanned"))
    assert old_thumbs.migrate_old_thumbs(str(r)) is None


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="root can write anywhere; Windows rights aren't set with chmod")
def test_a_read_only_or_missing_folder_is_tried_next_time(cache, tmp_path):
    r, pictures = results(tmp_path)
    assert old_thumbs.migrate_old_thumbs(str(tmp_path / "not connected")) is None
    os.chmod(r, 0o555)
    try:
        assert old_thumbs.migrate_old_thumbs(r) is None and not old_thumbs.is_done(r)
        assert os.path.exists(os.path.join(r, "A", "images", "thumbs", "X.jpg"))
    finally:
        os.chmod(r, 0o755)
    assert old_thumbs.migrate_old_thumbs(r) == 3 and old_thumbs.is_done(r)


def test_a_thumb_older_than_its_picture_is_deleted(cache, tmp_path):
    r = tmp_path / "results"
    (r / "A" / "images" / "thumbs").mkdir(parents=True)
    (r / "A" / "summary.csv").write_text("file\nX\n")
    (r / "A" / "run_info.json").write_text("{}")
    old = pic(r / "A" / "images" / "thumbs" / "X.jpg", time.time() - 100)
    p = pic(r / "A" / "images" / "X.png")
    assert old_thumbs.migrate_old_thumbs(str(r)) == 0
    assert not os.path.exists(old) and not os.path.exists(thumbs.path_for(str(r), p))


def test_the_app_moves_them_at_its_start(app):
    from conftest import App
    app.stop()
    final = os.path.join(app.out, "A3_P1")
    a = json.load(open(os.path.join(final, "run_info.json")))["zstacks"][0]["file"]
    t = pic(os.path.join(final, "images", "thumbs", a + ".jpg"))
    mark = os.path.join(app.dir, "cache", old_thumbs.MARK)
    assert os.path.isfile(mark)                     # this results folder was done at the first start
    os.remove(mark)
    again = App(app.dir)
    try:
        for _ in range(100):
            if not os.path.exists(t):
                break
            time.sleep(0.05)
        assert not os.path.exists(os.path.dirname(t)) and os.path.isfile(mark)
        assert again.get("/api/folder/A3_P1")["differences"] == []
    finally:
        again.stop()
