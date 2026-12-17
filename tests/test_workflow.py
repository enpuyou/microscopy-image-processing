"""The whole workflow through the app's addresses, as a person goes through the steps, on the sample scans.
Long, so only before a release (tests/run.py release, or pytest --release).

To add a step or a new end-to-end test: write a function marked like these, with a fresh app from fresh_app(tmp_path)."""
import os
import time
import urllib.parse
import urllib.request

import pytest
from conftest import SCAN, App, copy_scans, need

pytestmark = pytest.mark.release
LOOK = {"FITC": [300, 2500], "TRITC": [1000, 3100]}


def fresh_app(tmp_path):
    """The app with nothing chosen yet, and the sample scans in tmp_path/scans/A3_P1."""
    need(SCAN)
    copy_scans(tmp_path)
    return App(tmp_path, chosen=False)


def fetch(app, path, **query):
    with urllib.request.urlopen(f"http://127.0.0.1:{app.port}{path}?{urllib.parse.urlencode(query)}", timeout=60) as r:
        return r.read()


def test_choose_process_check_adjust_save_plot_and_open_again(tmp_path):
    app = fresh_app(tmp_path)
    try:
        # step 1: choose the scan folder; the results go next to it
        c = app.post("/api/config", input=app.scans, output=None)
        out = c["output"]
        assert c["input"] == app.scans and out == app.scans + "_processed" and c["how"] == "beside"
        assert app.folder()["status"] == "new"

        # process
        app.post("/api/process", folders=["A3_P1"])
        app.wait()
        row = app.folder()
        assert (row["status"], row["saved"], row["n"]) == ("done", "none", 8)

        # step 2: positions, then the check
        d = app.get("/api/folder/A3_P1")
        assert len(d["captures"]) == 8 and all(c["rot"] in (0, 90, 180, 270) for c in d["captures"])
        assert app.post("/api/check", folder="A3_P1", step="positions", on=True)["checks"]["positions"]

        # step 3: every image has its pictures, a small copy can be shown, then the check
        names = [r["file"] for r in d["summary"]]
        assert len(names) == 8
        for n in names:
            for end in ("_composite", "_green", "_red", "_brightfield", "_outlines"):
                assert fetch(app, "/rev/A3_P1/images/" + urllib.parse.quote(n + end) + ".png")[:4] == b"\x89PNG"
        assert fetch(app, "/api/thumb", folder="A3_P1", file=names[0] + "_composite")[:2] == b"\xff\xd8"
        assert app.post("/api/check", folder="A3_P1", step="images", on=True)["checks"]["images"]

        # save: everything is written the first time
        r = app.post("/api/save", folders=["A3_P1"])
        assert r["saved"] == ["A3_P1"] and r["wrote"]["A3_P1"]["kept"] == 0
        assert app.folder()["saved"] == "saved"
        assert os.path.isfile(os.path.join(out, "A3_P1", "summary.csv")) and os.path.isfile(os.path.join(out, "experiment_summary.csv"))

        # one brightness adjustment, then save: only that image is written again
        d = app.post("/api/adjust", folder="A3_P1", file=names[1], ranges=LOOK)
        assert d["saved"] == "unsaved" and [x["file"] for x in d["differences"]] == [names[1]]
        n_all = len(names) + len([z for z in d["zstacks"] if not z.get("error")])
        assert not app.folder()["checks"]["images"]          # a changed image is looked at again
        assert app.post("/api/check", folder="A3_P1", step="images", on=True)["checks"]["images"]
        w = app.post("/api/save", folders=["A3_P1"])["wrote"]["A3_P1"]
        assert (w["written"], w["kept"]) == (1, n_all - 1)
        assert app.folder()["saved"] == "saved" and app.get("/api/folder/A3_P1")["differences"] == []

        # step 4: the plots have data
        p = app.plot(kind="compare")
        assert "<svg" in p["svg"] and p["folders"] == ["A3_P1"] and p["table"]

        # another experiment is opened: this one is in the past scans
        other = os.path.join(app.dir, "other")
        os.makedirs(other)
        app.post("/api/config", input=other, output="")
        past = app.get("/api/recent")["list"]
        mine = next(x for x in past if x["input"] == app.scans)
        assert mine["output"] == out and mine["connected"]

        # and opened again from there, as the Open button does: everything as it was left
        app.post("/api/config", input=mine["input"], output=mine["output"], force=True)
        s = app.get("/api/state")
        assert (s["config"]["input"], s["config"]["output"]) == (app.scans, out)
        row = app.folder()
        assert (row["status"], row["saved"], row["adjusted"]) == ("done", "saved", 1)
        assert row["checks"]["positions"] and row["checks"]["images"]
    finally:
        app.stop()


def test_results_from_before_1_6_open_lose_their_thumbs_once_and_save_only_what_changed(tmp_path):
    """Results saved by 1.5 (old file names, small copies in images/thumbs/, a file someone added): 1.6 moves the
    small copies to its cache at its start, shows and plots the folder as it was, and after a turn on step 2 and a
    brightness on step 3 (one put back with Undo, then done again) saves only those two images, with the names now."""
    import json
    import shutil

    from PIL import Image
    from cellpipe import old_thumbs, pipeline
    from test_names import OLD, make_old

    need(SCAN)
    copy_scans(tmp_path)
    os.makedirs(tmp_path / "results")
    app = App(tmp_path)
    try:
        app.post("/api/process", folders=["A3_P1"])
        app.wait()
        app.post("/api/save", folders=["A3_P1"])
        plot = app.plot(kind="compare")["table"]
        names = [r["file"] for r in app.get("/api/folder/A3_P1")["summary"]]
    finally:
        app.stop()
    final = os.path.join(app.out, "A3_P1")
    pics = {f: open(os.path.join(final, f), "rb").read() for f in pipeline.files_in(final) if f.startswith("images/")}
    make_old(final)
    thumbs = os.path.join(final, "images", "thumbs")
    os.makedirs(thumbs)
    for n in names:
        for end in ("", "_TD", "_outlines"):
            Image.new("RGB", (8, 8)).save(os.path.join(thumbs, n + end + ".jpg"))
    with open(os.path.join(final, "notes.txt"), "w") as fh:
        fh.write("mine")
    info = json.load(open(os.path.join(final, "run_info.json")))
    info["files"] += [f"images/thumbs/{n}{e}.jpg" for n in names for e in ("", "_TD", "_outlines")]
    json.dump(info, open(os.path.join(final, "run_info.json"), "w"))
    shutil.rmtree(tmp_path / "cache")                    # a computer that never ran 1.6

    app = App(tmp_path)
    try:
        for _ in range(200):                             # moved in the background at the start
            if not os.path.exists(thumbs) and os.path.isfile(tmp_path / "cache" / old_thumbs.MARK):
                break
            time.sleep(0.05)
        assert not os.path.exists(thumbs) and len(list((tmp_path / "cache" / "thumbs").rglob("*.jpg"))) == 3 * len(names)
        assert not [f for f in json.load(open(os.path.join(final, "run_info.json")))["files"] if "thumbs" in f]
        d = app.get("/api/folder/A3_P1")
        assert d["saved"] == "saved" and d["files_old_names"] and d["differences"] == []
        for n in names[:2]:
            for end in ("_composite", "_green", "_red", "_brightfield", "_outlines"):
                f = f"images/{n}{end}.png"
                assert fetch(app, "/rev/A3_P1/" + urllib.parse.quote(f)) == pics[f] == fetch(app, "/saved/A3_P1/" + urllib.parse.quote(f))
        assert app.plot(kind="compare")["table"] == plot

        # step 2: one image turned (not undone from step 4); step 3: one brightness, undone, then done again
        turned, bright = names[2], names[4]
        was = {r["file"]: r["rotation_ccw_deg"] for r in d["summary"]}[turned]
        app.post("/api/scan", folder="A3_P1", file=turned, turn=(was + 90) % 360)
        app.post("/api/process", folders=["A3_P1"])
        app.wait()
        app.post("/api/adjust", folder="A3_P1", file=bright, ranges=LOOK)
        diffs = {x["file"]: x for x in app.get("/api/folder/A3_P1")["differences"]}
        assert set(diffs) == {turned, bright} and diffs[bright]["undo"] and not diffs[turned]["undo"]
        assert app.call("/api/undo", {"folder": "A3_P1", "file": turned})[0] == 400
        assert [x["file"] for x in app.post("/api/undo", folder="A3_P1", file=bright)["differences"]] == [turned]
        app.post("/api/adjust", folder="A3_P1", file=bright, ranges=LOOK)

        # save: only the two images are written, with the names now; what someone added stays
        w = app.post("/api/save", folders=["A3_P1"])["wrote"]["A3_P1"]
        n_all = len(names) + len([z for z in d["zstacks"] if not z.get("error")])
        assert (w["written"], w["kept"]) == (2, n_all - 2)
        files = pipeline.files_in(final)
        assert not [f for f in files if f.endswith(OLD)] and "notes.txt" in files and pipeline.added_files(final) == {"notes.txt"}
        for n in names:
            if n not in (turned, bright):
                assert open(os.path.join(final, "images", n + "_brightfield.png"), "rb").read() == pics[f"images/{n}_brightfield.png"]
        assert app.get("/api/folder/A3_P1")["differences"] == [] and app.folder()["saved"] == "saved"
        assert app.plot(kind="compare")["folders"] == ["A3_P1"]
    finally:
        app.stop()
