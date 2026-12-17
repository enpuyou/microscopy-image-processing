"""The whole workflow through the app's addresses, as a person goes through the steps, on the sample scans.
Long, so only before a release (tests/run.py release, or pytest --release).

To add a step or a new end-to-end test: write a function marked like these, with a fresh app from fresh_app(tmp_path)."""
import os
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
