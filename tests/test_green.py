"""Scans without a red channel: stained area with one cutoff for every image."""
import json
import os
import shutil
import urllib.parse
import urllib.request

import numpy as np
import pandas as pd
import pytest
import tifffile

from cellpipe import brightness, core, methods, pipeline, plots, survey, zstack
from conftest import SCAN, need

RNG = np.random.default_rng(1)


def image(cells=0, level=2000, haze=0, size=256):
    """Noise like an empty scan, with square cells of 20 x 20 px."""
    a = np.clip(RNG.normal(haze, 40, (size, size)), 0, 4095)
    for i in range(cells):
        a[10 + 50 * (i // 4):30 + 50 * (i // 4), 10 + 50 * (i % 4):30 + 50 * (i % 4)] = level
    return a.astype(np.uint16)


def render(tmp_path, a, **settings):
    for d in ("images/thumbs", "particles"):
        os.makedirs(tmp_path / d, exist_ok=True)
    S = pipeline.settings_with_defaults({"threshold": "fixed", "display": {"FITC": [200, 3000]}, **settings})
    return pipeline.render_capture({"FITC": a}, "x", True, S["display"], S, str(tmp_path))


def test_background_ignores_cells():
    empty, full = brightness.background(image()), brightness.background(image(cells=8))
    assert abs(empty - full) < 25 and 90 < empty < 180


def test_suggested_black_is_above_the_noise_but_below_the_cells():
    ms = [brightness.measure(image(cells=c, level=v)) for c, v in ((0, 0), (1, 500), (4, 2000), (8, 3500))]
    lo, hi = brightness.suggest(ms)
    assert 100 <= lo <= 250 and hi > 2000
    assert brightness.stained(ms[0], lo) < 0.1
    assert brightness.stained(ms[2], lo) == pytest.approx(100 * 1600 / 65536, abs=0.1)


def test_specks_are_left_out():
    a = np.zeros((64, 64), np.uint16)
    a[5, 5], a[20:24, 20:24] = 900, 900
    assert brightness.mask(a, 200, 1).sum() == 17 and brightness.mask(a, 200, 10).sum() == 16
    assert brightness.mask(a * 0, 200, 10).sum() == 0


def test_examples_are_different_images():
    ms = {i: brightness.measure(image(cells=i, level=800 + 200 * i)) for i in range(6)}
    got = brightness.examples(ms)
    assert len({k for _, k in got}) == 4 and got[0][0] == "Dimmest"
    assert len(brightness.examples({1: ms[1]})) == 1


def test_everything_above_black_counts_and_nothing_else(tmp_path):
    a = image(cells=3, level=600)
    row, bands = render(tmp_path, a)
    assert row["stained_px"] == row["green_area_px"] == int((a > 200).sum()) == sum(b["stained_px"] for b in bands)
    assert row["green_threshold"] == 200 and not [k for k in row if "red" in k or "dead" in k or "live" in k]
    assert not os.path.exists(tmp_path / "images" / "x_red.png")


def test_an_image_without_cells_is_not_stained(tmp_path):
    """Its own automatic threshold would count noise."""
    a = image()
    auto, _ = render(tmp_path, a, threshold="image", display={"FITC": [0, 3000]})
    fixed, _ = render(tmp_path, a)
    assert auto["stained_density_pct"] > 5 and fixed["stained_density_pct"] < 0.01


def test_the_cutoff_does_not_depend_on_the_rest_of_the_image(tmp_path):
    dim, bright = image(cells=1, level=400), image(cells=1, level=400)
    bright[200:220, 200:220] = 4000
    a, b = render(tmp_path, dim)[0]["stained_px"], render(tmp_path, bright)[0]["stained_px"]
    assert 380 <= b - a <= 420      # only the added cell


def test_a_set_level_is_a_share_of_the_range(tmp_path):
    a = image(cells=3, level=900)
    a[200:220, 200:220] = 600           # can be seen, but is below 20% of full: 200 + 0.2 * 2800 = 760
    row, _ = render(tmp_path, a, count_from={"FITC": 20, "TRITC": 20})
    assert row["green_threshold"] == 760 and row["stained_px"] == (a > 760).sum() == 1200
    assert render(tmp_path, a, count_from={"FITC": 10, "TRITC": 20})[0]["stained_px"] == (a > 480).sum() == 1600


def test_red_has_its_own_level(tmp_path):
    for d in ("images/thumbs", "particles"):
        os.makedirs(tmp_path / d, exist_ok=True)
    g, r = image(cells=4, level=2000), image(cells=2, level=1500)
    S = pipeline.settings_with_defaults({"threshold": "fixed", "count_from": {"FITC": 20, "TRITC": 10}, "display": {"FITC": [500, 3600], "TRITC": [1000, 3000]}})
    row, _ = pipeline.render_capture({"FITC": g, "TRITC": r}, "x", True, S["display"], S, str(tmp_path))
    assert (row["green_threshold"], row["red_threshold"], row["dead_px"], row["live_px"]) == (1120, 1200, 800, 800)
    S["count_from"]["TRITC"] = 30
    row, _ = pipeline.render_capture({"FITC": g, "TRITC": r}, "x", True, S["display"], S, str(tmp_path))
    assert row["dead_px"] == 0 and row["live_px"] == 1600


def test_settings_from_before_the_level_count_everything_above_black():
    assert pipeline.settings_with_defaults({"threshold": "fixed"})["count_from"] == {"FITC": 0, "TRITC": 0}
    assert pipeline.settings_with_defaults({})["count_from"] == {"FITC": 20, "TRITC": 20}


def test_flags_for_one_cutoff():
    """Background above the cutoff is flagged; nothing stained is said but saturation doesn't matter."""
    def flags(count, top):
        r = dict(file="x", use=True, layout_flags="", green_count=count, green_threshold=230, green_background_top=top,
                 green_saturated_pct=5.0, focus=1.0, stained_density_pct=1.0)
        return str(pipeline._qc(pd.DataFrame([r]), pipeline.settings_with_defaults({"threshold": "fixed"})))
    got = flags(3, 265)
    assert "brighter than the cutoff" in got and "saturated" not in got
    assert "counts as 0" in flags(0, 100) and "brighter than the cutoff" not in flags(0, 100)


def test_stack_range_follows_the_experiment():
    assert zstack.standard(60) == {"FITC": [12982, 111962], "TRITC": [18921, 64569]}
    assert zstack.standard(240, ["FITC"], {"FITC": [240, 2000], "TRITC": [1, 2]}) == {"FITC": [9600, 120000]}


# ---------- a whole folder: the sample scans, read as if they had no red

def without_red(monkeypatch):
    load, read = core.load, survey.read
    monkeypatch.setattr(core, "load", lambda p: (lambda r: ({k: v for k, v in r[0].items() if k != "TRITC"}, *r[1:]))(load(p)))
    monkeypatch.setattr(survey, "read", lambda p: (lambda m: {**m, "channels": [c for c in m["channels"] if c != "TRITC"]})(read(p)))
    monkeypatch.setattr(zstack, "find", lambda *a: [])


@pytest.fixture(scope="module")
def green_done(tmp_path_factory):
    """Two folders processed without red, once for all tests."""
    need(SCAN)
    out = tmp_path_factory.mktemp("green") / "results"
    with pytest.MonkeyPatch.context() as m:
        without_red(m)
        process_green(out)
    return out


@pytest.fixture
def green_scan(green_done, monkeypatch, tmp_path):
    """A fresh copy of them, so tests can't affect each other."""
    without_red(monkeypatch)
    return str(shutil.copytree(green_done, tmp_path / "results"))


def process_green(out):
    for name, gain in (("A3_P1", 40), ("B3_P1", 60)):
        pipeline.process_folder(SCAN, str(out / name), {"threshold": "fixed", "display": {"FITC": [500, 3600]}})
        info = json.load(open(out / name / "run_info.json"))
        info["microscope"]["gain"] = [[{"green": gain}, 8]]
        json.dump(info, open(out / name / "run_info.json", "w"))


def test_a_folder_without_red(green_scan):
    d = os.path.join(green_scan, "A3_P1")
    s, info = pd.read_csv(os.path.join(d, "summary.csv")), json.load(open(os.path.join(d, "run_info.json")))
    assert info["channels"] == ["FITC"] and info["settings"]["threshold"] == "fixed"
    assert (s["stained_density_pct"] > 0).all() and "red_count" not in s and "dead_px" not in s
    t = tifffile.imread(os.path.join(d, "raw_oriented", "Captured.tif"))
    assert t.shape[0] == 2 and s.loc[0, "stained_px"] == (t[0] > 500).sum()

    r = pipeline.adjust_capture(d, "Captured", {"FITC": [900, 3600]}, {"display": {"FITC": [500, 3600]}})
    assert r["stained_px"] == (t[0] > 900).sum() and r["green_threshold"] == 900     # its own black point
    assert bool(r["display_adjusted"])
    assert json.load(open(os.path.join(d, "run_info.json")))["adjusted"] == {"Captured": {"FITC": [900, 3600]}}
    S = {"threshold": "fixed", "display": {"FITC": [500, 3600]}, "layout": info["settings"]["layout"]}
    assert pipeline.folder_status(None, d, S)[0] == "done"
    assert [c["text"] for c in plots.render(green_scan, dict(kind="compare"))[2]["cautions"]] == ["Own cutoff in 1 image"]
    m = methods.write(green_scan, ["A3_P1", "B3_P1"])
    assert "except the 1 image adjusted individually" in m["text"] and any("moves the threshold" in n for n in m["notes"])

    i = json.load(open(os.path.join(d, "run_info.json")))       # adjusted when that only changed how it looked
    del i["own_cutoffs"]
    json.dump(i, open(os.path.join(d, "run_info.json"), "w"))
    assert pipeline.what_changed(SCAN, i, S) == ["method"] and pipeline.folder_status(None, d, S)[0] == "done"  # can't be processed
    r = pipeline.adjust_capture(d, "Captured", None, {"display": {"FITC": [500, 3600]}})
    assert r["stained_px"] == (t[0] > 500).sum() and pipeline.folder_status(None, d, S)[0] == "done"


def test_green_is_counted_the_same_with_and_without_red(green_scan, tmp_path, monkeypatch):
    """The default, without a choice of how to count: the same green gives the same cutoff and the same colonies."""
    a = pipeline.process_folder(SCAN, str(tmp_path / "a" / "A3_P1"), {"display": {"FITC": [500, 3600]}})
    monkeypatch.undo()
    b = pipeline.process_folder(SCAN, str(tmp_path / "b" / "A3_P1"), {})
    assert "red_count" not in a and "red_count" in b
    for c in ("green_threshold", "green_count", "green_area_px"):
        assert (a[c] == b[c]).all() and (a[c] > 0).all(), c
    assert (a["green_threshold"] > 600).all()                   # well above black, so what counts can be seen
    assert "\"Default\" automatic threshold" in methods.write(str(tmp_path / "a"), ["A3_P1"])["text"]


def test_plots_without_red(green_scan):
    for p in (dict(kind="compare"), dict(kind="compare", style="paired"), dict(kind="compare", measures="cells"), dict(kind="scatter")):
        _, table, info = plots.render(green_scan, p)
        assert len(table) == 2 and "Dead" not in str(table)
        assert not any("gain" in c for c in info["cautions"])       # expected; it is in the methods text
    _, table, _ = plots.render(green_scan, dict(kind="profile"))
    assert set(table["area"]) == {"stained"}
    assert plots.panel_ids(green_scan, dict(kind="compare")) == [("Stained area", "stained_density_pct")]


def test_methods_text_without_red(green_scan):
    m = methods.write(green_scan, ["A3_P1", "B3_P1"])
    assert "TRITC" not in m["text"] and "dead" not in m["text"] and "same cutoff for every image" in m["text"]
    assert any("detector gain" in n for n in m["notes"])
    assert "Detector gain (green) ranged from 40 to 60 between images" in m["text"]


@pytest.mark.parametrize("p", [dict(kind="compare", style="bars"), dict(kind="scatter"), dict(kind="scatter", by="capture", folder="A3_P1")])
def test_the_note_says_n_and_sits_right_under_the_plot(green_scan, p):
    plots.plt.close("all")
    with plots._lock, plots.rc(p):
        fig = plots.make(green_scan, p)[0]
    note = fig.texts[-1]
    r = fig.canvas.get_renderer()
    low = min(ax.get_tightbbox(r).y0 for ax in fig.axes if ax.get_visible())
    assert 5 < low - note.get_window_extent(r).y1 < 60
    if p["kind"] == "compare":
        assert "n = 1 sample" in " ".join(note.get_text().split())


# ---------- in the app

def test_scans_with_red_are_not_asked_for_a_range(app):
    assert app.get("/api/state")["red"] is True
    assert app.folder()["status"] == "done"
    assert app.plot(kind="compare")["cautions"] == []


def test_a_level_set_on_step_1_is_the_baseline_for_every_image(app):
    r = app.get("/api/range")
    assert r["how"] == "image" and len(r["spread"]) == len(r["redspread"]) == 3
    t = app.get("/api/range", how="fixed", cf=20, rcf=30)
    assert (t["how"], t["level"], t["redlevel"], t["range"]) == ("fixed", 20, 30, [500, 3600]) and t["stained"] != r["stained"]
    assert app.get("/api/state")["settings"]["threshold"] == "auto"         # only looked at
    assert app.call("/api/range?how=fixed&cf=100")[0] == 400 and app.call("/api/range?how=x")[0] == 400
    assert app.call("/api/setup", {"range": [500, 3600], "how": "fixed", "level": -1})[0] == 400
    app.post("/api/setup", range=[500, 3600], red=[1000, 3100], min_size=1, how="fixed", level=20, redlevel=30)
    assert app.folder()["status"] == "outdated"
    app.post("/api/process", folders=["A3_P1"])
    app.wait()
    d = os.path.join(app.out, ".cellpipe_work", "A3_P1")
    s = pd.read_csv(os.path.join(d, "summary.csv")).set_index("file")
    assert set(s.green_threshold) == {1120} and set(s.red_threshold) == {1630}
    assert app.folder()["status"] == "done"
    for x in t["examples"]:             # the window said so before
        assert x["dead"] == pytest.approx(s.loc[x["file"]].dead_fraction_pct, abs=1e-3)
    # step 3: the same share of the image's own range
    c = app.post("/api/adjust", folder="A3_P1", file="Captured", ranges={"FITC": [300, 2300], "TRITC": [1000, 3100]})
    row = next(x for x in c["summary"] if x["file"] == "Captured")
    assert row["green_threshold"] == 700 and row["red_threshold"] == 1630 and app.folder()["status"] == "done"
    app.post("/api/adjust", folder="A3_P1", file="Captured", ranges=None)
    assert "20% (green) and 30% (red) of the way" in app_methods(d)
    app.post("/api/setup", range=[500, 3600], red=[1000, 3100], min_size=1, how="image")
    assert app.folder()["status"] == "outdated" and app.get("/api/state")["settings"]["count_from"] == {"FITC": 20, "TRITC": 30}


def app_methods(folder):
    return methods.write(os.path.dirname(folder), [os.path.basename(folder)])["text"]


def test_folders_counted_in_different_ways_are_named(green_scan):
    i = os.path.join(green_scan, "B3_P1", "run_info.json")
    info = json.load(open(i))
    info["settings"].update(threshold="image")
    json.dump(info, open(i, "w"))
    got = [c for c in plots.render(green_scan, dict(kind="compare"))[2]["cautions"] if c["rule"] == "counting"]
    assert len(got) == 1 and "Fiji's method: B3_P1" in got[0]["why"] and "Everything above black: A3_P1" in got[0]["why"]


def test_the_range_can_be_tried_before_it_is_chosen(app):
    r = app.get("/api/range")
    assert r["n"] == 8 and r["range"] == r["suggested"] and len(r["examples"]) == 4
    assert app.get("/api/range", lo=3000, hi=4000)["stained"] < r["stained"]
    assert app.get("/api/state")["settings"]["display"]["FITC"] == [500, 3600]      # only looked at
    assert app.call("/api/range?lo=500&hi=400")[0] == 400
    app.post("/api/setup", range=[300, 2000], min_size=10)
    s = app.get("/api/state")["settings"]
    assert s["display"]["FITC"] == [300, 2000] and s["range_set"] is True and s["min_size"] == 10
    assert app.folder()["status"] == "outdated"


def test_scans_with_red_have_the_same_window(app):
    """Its numbers for the range in use are those of the processed images, and a change is only looked at until it is chosen."""
    r = app.get("/api/range")
    assert (r["range"], r["red"], r["smallest"]) == (r["suggested"], r["suggested_red"], 1) == ([500, 3600], [1000, 3100], 1)
    s = pd.read_csv(os.path.join(app.out, "A3_P1", "summary.csv")).set_index("file")
    assert r["n"] == len(s) and len(r["examples"]) == 4
    for x in r["examples"]:
        row = s.loc[x["file"]]
        assert x["stained"] == pytest.approx(row.live_density_pct + row.dead_density_pct, abs=2e-4)
        assert x["dead"] == pytest.approx(row.dead_fraction_pct, abs=1e-3)
    assert r["dead"] == pytest.approx(s.dead_fraction_pct.median(), abs=1e-3)
    other = app.get("/api/range", lo=500, hi=3600, rlo=500, rhi=3100, min=10)
    assert other["red"] == [500, 3100] and other["stained"] != r["stained"]
    assert app.call("/api/range?lo=500&hi=3600&rlo=900&rhi=800&min=1")[0] == 400
    assert app.folder()["status"] == "done"
    assert app.call("/api/setup", {"range": [500, 3600], "red": [900, 800]})[0] == 400
    app.post("/api/setup", range=[500, 3600], red=[1000, 3100], min_size=1)
    assert app.folder()["status"] == "done"             # the same numbers: nothing to do
    app.post("/api/setup", range=[400, 3600], red=[900, 3000], min_size=5)
    s = app.get("/api/state")["settings"]
    assert s["display"] == {"FITC": [400, 3600], "TRITC": [900, 3000]} and s["min_size"] == 5
    assert app.folder()["status"] == "outdated"


def test_example_images_show_what_is_counted(app):
    x = app.get("/api/range")["examples"][0]
    q = dict(folder=x["folder"], file=x["file"], lo=500, hi=3600, rlo=1000, rhi=3100, min=1)
    for counted in (0, 1):
        url = f"http://127.0.0.1:{app.port}/api/range/image?" + urllib.parse.urlencode({**q, "counted": counted})
        with urllib.request.urlopen(url, timeout=60) as r:
            assert r.headers["Content-Type"] == "image/png" and len(r.read()) > 500


def test_a_slider_that_makes_noise_count_is_flagged(app):
    f = lambda r: next(x for x in app.post("/api/adjust", folder="A3_P1", file="Captured", ranges=r)["summary"] if x["file"] == "Captured")
    assert "noise" in f({"FITC": [-1000, 600], "TRITC": [1000, 3100]})["qc_flags"]
    assert "noise" not in str(f(None)["qc_flags"])


def test_numbers_must_be_whole(app):
    for bad in ("500.5", "", "x", "-3"):
        code, r = app.call("/api/range?lo=%s&hi=3600&rlo=1000&rhi=3100&min=1" % bad)[:2]
        assert code == 400 or bad == "", (bad, r)
    assert app.call("/api/setup", {"range": ["", 3600]})[0] == 400 and app.call("/api/setup", {"range": [500, 3600], "min_size": ""})[0] == 400


def test_saving_settings_keeps_what_another_window_chose(app):
    app.post("/api/setup", range=[300, 2000], red=[1000, 3100], min_size=7, how="fixed", level=30, redlevel=30)
    app.post("/api/settings", engine="python")
    s = app.get("/api/state")["settings"]
    assert (s["display"]["FITC"], s["min_size"], s["threshold"], s["count_from"]["FITC"]) == ([300, 2000], 7, "fixed", 30)
