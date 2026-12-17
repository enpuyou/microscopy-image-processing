"""Step 4, one folder: what differs from the saved results, image by image, and putting one image back as it was saved."""
import urllib.request

from conftest import ROOT  # noqa: F401  (the test app)

LOOK = {"FITC": [300, 2500], "TRITC": [1000, 3100]}


def diffs(app):
    return app.get("/api/folder/A3_P1")["differences"]


def test_a_saved_folder_has_no_differences_and_nothing_to_undo(app):
    assert app.folder()["saved"] == "saved" and diffs(app) == []
    first = app.get("/api/folder/A3_P1")["summary"][0]["file"]
    assert app.call("/api/undo", {"folder": "A3_P1", "file": first})[0] == 400


def test_brightness_shows_what_changed_and_undo_puts_it_back(app):
    d = app.get("/api/folder/A3_P1")
    a = d["summary"][1]["file"]
    saved = {r["file"]: r for r in d["summary"]}[a]
    app.post("/api/adjust", folder="A3_P1", file=a, ranges=LOOK)
    x, = diffs(app)
    assert x["file"] == a and not x["stack"] and x["change"] == "changed" and x["undo"]
    assert x["display"][0]["FITC"] == [saved["green_display_lo"], saved["green_display_hi"]] and x["display"][1]["FITC"] == LOOK["FITC"]
    assert any(k == "green_count" for k, _, _ in x["numbers"])
    # the picture as it was saved can be shown next to the new one
    with urllib.request.urlopen(f"http://127.0.0.1:{app.port}/saved/A3_P1/images/{a.replace(' ', '%20')}_composite.png") as r:
        assert r.status == 200 and r.read(4) == b"\x89PNG"
    assert app.call("/saved/A3_P1/../../config.json")[0] == 404
    d = app.post("/api/undo", folder="A3_P1", file=a)
    assert d["differences"] == [] and "counts" not in d["changed"]
    assert {r["file"]: r for r in d["summary"]}[a]["green_count"] == saved["green_count"]
    assert app.call("/api/undo", {"folder": "A3_P1", "file": a})[0] == 400      # nothing left to undo


def test_a_z_stack_sum_is_put_back_too(app):
    z = next((z for z in app.get("/api/folder/A3_P1")["zstacks"] if not z.get("error")), None)
    if not z:
        return
    lo, hi = z["display"]["FITC"]
    app.post("/api/zstack", folder="A3_P1", file=z["file"], ranges={**z["display"], "FITC": [lo + 1000, hi - 1000]})
    x, = diffs(app)
    assert x["stack"] and x["undo"] and x["display"][1]["FITC"] == [lo + 1000, hi - 1000]
    assert app.post("/api/undo", folder="A3_P1", file=z["file"])["differences"] == []


def test_turning_a_scan_is_shown_but_undone_on_step_2(app):
    a = app.get("/api/folder/A3_P1")["summary"][2]["file"]
    was = {r["file"]: r for r in app.get("/api/folder/A3_P1")["summary"]}[a]["rotation_ccw_deg"]
    app.post("/api/scan", folder="A3_P1", file=a, turn=(was + 90) % 360)
    app.post("/api/process", folders=["A3_P1"])
    app.wait()
    x = next(x for x in diffs(app) if x["file"] == a)
    assert x["turned"] == [was, (was + 90) % 360] and not x["undo"]
    assert app.call("/api/undo", {"folder": "A3_P1", "file": a})[0] == 400


def test_saving_writes_only_the_changed_image(app):
    d = app.get("/api/folder/A3_P1")
    a, n = d["summary"][1]["file"], len(d["summary"]) + len([z for z in d["zstacks"] if not z.get("error")])
    app.post("/api/adjust", folder="A3_P1", file=a, ranges=LOOK)
    r = app.post("/api/save", folders=["A3_P1"])
    w = r["wrote"]["A3_P1"]
    assert (w["written"], w["kept"]) == (1, n - 1) and w["files_kept"] > w["files_written"]
    assert diffs(app) == [] and app.folder()["saved"] == "saved"
