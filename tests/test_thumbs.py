"""Small copies of the pictures live in the app's cache, never in a results folder."""
import os
import time
import urllib.request

import pytest
from PIL import Image

from cellpipe import pipeline, thumbs

LOOK = {"FITC": [300, 2500], "TRITC": [1000, 3100]}


def thumb(app, file, **q):
    query = "&".join([f"folder=A3_P1&file={file.replace(' ', '%20')}"] + [f"{k}={v}" for k, v in q.items()])
    with urllib.request.urlopen(f"http://127.0.0.1:{app.port}/api/thumb?{query}") as r:
        assert r.headers["Content-Type"] == "image/jpeg"
        return r.read()


def listing(d):
    return {os.path.join(r, f): os.stat(os.path.join(r, f)).st_mtime_ns for r, _, fs in os.walk(d) for f in fs}


def cached(app):
    return [os.path.join(r, f) for r, _, fs in os.walk(os.path.join(app.dir, "cache")) for f in fs if f.endswith(".jpg")]


def test_a_new_save_has_no_thumbs_and_viewing_writes_nothing_there(app):
    final = os.path.join(app.out, "A3_P1")
    assert not os.path.exists(os.path.join(final, "images", "thumbs"))
    before = listing(app.out)
    a = app.get("/api/folder/A3_P1")["summary"][0]["file"]
    for kind in ("_composite", "_brightfield", "_outlines"):
        data = thumb(app, a + kind)
        assert data[:2] == b"\xff\xd8"
    assert listing(app.out) == before                                   # only the cache got them
    assert len(cached(app)) == 3 and all(max(Image.open(p).size) <= thumbs.SIDE for p in cached(app))
    assert app.call("/api/thumb?folder=A3_P1&file=../../x")[0] == 404


def test_a_changed_image_gets_a_new_thumb(app):
    a = app.get("/api/folder/A3_P1")["summary"][1]["file"]
    old = thumb(app, a + "_composite")
    app.post("/api/adjust", folder="A3_P1", file=a, ranges=LOOK)
    new = thumb(app, a + "_composite")
    assert new != old and len(cached(app)) == 2
    assert thumb(app, a + "_composite", saved=1) == old                               # the saved version still has its own


def test_older_results_with_thumbs_still_open_and_the_next_save_leaves_them_out(app):
    final = os.path.join(app.out, "A3_P1")
    a = app.get("/api/folder/A3_P1")["summary"][0]["file"]
    os.makedirs(os.path.join(final, "images", "thumbs"))
    old = os.path.join(final, "images", "thumbs", a + ".jpg")
    Image.new("RGB", (8, 8)).save(old)
    assert thumb(app, a + "_composite")[:2] == b"\xff\xd8"
    assert "images/thumbs/" + a + ".jpg" not in app.get("/api/folder/A3_P1")["files"]
    app.post("/api/adjust", folder="A3_P1", file=a, ranges=LOOK)       # starts from the saved version
    assert not os.path.exists(os.path.join(app.out, ".cellpipe_work", "A3_P1", "images", "thumbs"))
    app.post("/api/save", folders=["A3_P1"])
    assert not os.path.exists(os.path.join(final, "images", "thumbs"))
    assert app.get("/api/folder/A3_P1")["differences"] == []


# ---------- cleaning up

def fill(root, name, size, used):
    d = os.path.join(root, name)
    os.makedirs(d)
    with open(os.path.join(d, "x-1.jpg"), "wb") as f:
        f.write(b"x" * size)
    with open(os.path.join(d, thumbs.USED), "w"):
        pass
    os.utime(os.path.join(d, thumbs.USED), (used, used))
    return d


def test_cleanup_removes_old_and_then_the_least_used(tmp_path, monkeypatch):
    monkeypatch.setenv("CELLPIPE_CACHE", str(tmp_path / "cache"))
    r, now = thumbs.root(), time.time()
    day = 86400
    old = fill(r, "a" * 16, 10, now - 61 * day)
    recent = fill(r, "b" * 16, 10, now - 1 * day)
    older = fill(r, "c" * 16, 10, now - 30 * day)
    newest = fill(r, "d" * 16, 10, now)
    mine = fill(r, "not one of ours", 10, now - 400 * day)            # not named by a hash: left alone
    outside = tmp_path / "elsewhere.jpg"
    outside.write_bytes(b"keep")
    gone = thumbs.cleanup(now=now)
    assert gone == [old] and all(os.path.isdir(d) for d in (recent, older, newest, mine))
    gone = thumbs.cleanup(cap=25, now=now)                              # 30 bytes: the least recently used goes
    assert gone == [older] and os.path.isdir(recent) and os.path.isdir(newest)
    assert outside.read_bytes() == b"keep" and os.path.isdir(mine)


@pytest.mark.parametrize("odd", ["", "relative/path"])
def test_cleanup_does_nothing_with_an_odd_cache_path(tmp_path, monkeypatch, odd):
    monkeypatch.chdir(tmp_path)
    fill(str(tmp_path / "relative" / "path" / "thumbs"), "a" * 16, 10, 0)
    monkeypatch.setattr(thumbs, "root", lambda: odd + "/thumbs" if odd else "")
    assert thumbs.cleanup(now=time.time()) == []
    assert os.path.isdir(tmp_path / "relative" / "path" / "thumbs" / ("a" * 16))


def test_many_asks_at_once_make_one_good_thumb(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    monkeypatch.setenv("CELLPIPE_CACHE", str(tmp_path / "cache"))
    pic = tmp_path / "res" / "images" / "a.png"
    os.makedirs(pic.parent)
    Image.new("RGB", (1024, 1024), (0, 200, 0)).save(pic)
    with ThreadPoolExecutor(8) as ex:
        got = list(ex.map(lambda _: thumbs.get(str(tmp_path / "res"), str(pic)), range(16)))
    assert len(set(got)) == 1
    files = os.listdir(thumbs.folder_for(str(tmp_path / "res")))
    assert sorted(f for f in files if not f.startswith(".")) == [os.path.basename(thumbs.path_for(str(tmp_path / "res"), str(pic)))]
    assert pipeline.THUMB == thumbs.SIDE
