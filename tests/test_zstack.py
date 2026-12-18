"""Z-stack sums: the same images as the lab made by hand in Fiji, turned like the captures."""
import glob
import io
import json
import os
import urllib.error
import urllib.parse
import urllib.request

import nd2
import numpy as np
import pandas as pd
import pytest
import tifffile
from PIL import Image

from cellpipe import core, pipeline, zstack
from conftest import MANUAL, need

STACK = "SUM_ND Acquisition"


# ---------- against the hand-made A2_P1 images

@pytest.fixture(scope="module")
def a2(tmp_path_factory):
    need(MANUAL)
    return zstack.add_slices(os.path.join(MANUAL, "ND Acquisition.nd2"))


def by_hand(name):
    return np.asarray(Image.open(os.path.join(MANUAL, name + ".png")).convert("RGB")).astype(int)


def test_sum_matches_the_hand_made_image(a2):
    sums, info = a2
    assert info["slices"] == 60
    plain, _ = zstack.render(sums, zstack.standard(60))
    assert abs(plain - by_hand(STACK)).max() <= 1


def test_composite_matches_the_hand_made_image(a2):
    """The hand-made composite had its own green and red ranges; brightfield is the app's own scaling."""
    _, over = zstack.render(a2[0], {"FITC": [15093, 131428], "TRITC": [13611, 71373]})
    assert abs(over - by_hand(STACK + "_composite")).max() <= 2


def test_stack_is_turned_like_the_capture_at_its_spot(a2):
    ori = pipeline.check_layout(MANUAL)[0]
    rot, like, _ = core.side_of(a2[1]["x"], a2[1]["y"], pipeline.capture_positions(MANUAL), ori)
    assert (rot, like) == (ori["Captured"]["rot"], "Captured") and rot == 90


def test_only_stacks_are_found():
    need(MANUAL)        # also holds captures and a stitched Large Image
    assert [os.path.basename(p) for p in zstack.find(MANUAL)] == ["ND Acquisition.nd2"]


# ---------- rules

def test_range_follows_the_number_of_slices():
    assert zstack.standard(60) == zstack.DISPLAY
    assert zstack.standard(120, ["FITC"]) == {"FITC": [2 * v for v in zstack.DISPLAY["FITC"]]}


def test_stack_away_from_every_capture_is_not_turned():
    assert core.side_of(9000, 0, {"a": (0, 0)}, {"a": {"rot": 90}}) == (0, None, None)
    assert core.side_of(50, 0, {"a": (0, 0)}, {"a": {"rot": 90}}) == (90, "a", None)


def test_green_only_stack_has_no_red():
    plain, over = zstack.render({"FITC": np.full((4, 4), 200000)}, zstack.standard(60, ["FITC"]))
    assert plain[0, 0].tolist() == [0, 255, 0] and over is None


def test_sum_saves_green_and_red_alone_like_a_capture(tmp_path):
    os.makedirs(tmp_path / "images")
    both = {"FITC": np.full((4, 4), 200000.0), "TRITC": np.full((4, 4), 200000.0)}
    assert zstack._images(str(tmp_path), "SUM_x", both, zstack.standard(60, ["FITC", "TRITC"]))
    pix = lambda end: np.asarray(Image.open(tmp_path / "images" / f"SUM_x{end}.png").convert("RGB"))[0, 0].tolist()
    assert (pix("_green"), pix("_red"), pix("_composite")) == ([0, 255, 0], [255, 0, 0], [255, 255, 0])
    os.remove(tmp_path / "images" / "SUM_x_red.png")
    zstack._images(str(tmp_path), "SUM_x", {"FITC": both["FITC"]}, zstack.standard(60, ["FITC"]))
    assert pix("_green") == [0, 255, 0] and not os.path.exists(tmp_path / "images" / "SUM_x_red.png")   # green only: no red


def test_capture_without_signal_is_flagged_and_counts_nothing(tmp_path):
    """Dimmer than the display range starts: black on screen, so 0 particles, not 1 of the whole image."""
    for d in ("images/thumbs", "particles"):
        os.makedirs(tmp_path / d)
    rng = np.random.default_rng(0)
    ch = {"FITC": rng.integers(0, 380, (64, 64)).astype(np.uint16), "TRITC": np.zeros((64, 64), np.uint16)}
    ch["TRITC"][10:20, 10:20] = 3000
    S = pipeline.settings_with_defaults()
    row, _ = pipeline.render_capture(ch, "x", True, S["display"], S, str(tmp_path))
    assert (row["green_count"], row["green_area_px"], row["live_px"]) == (0, 0, 0)
    assert row["red_count"] == 1 and row["dead_px"] == 100
    row.update(focus=1.0, green_saturated_pct=0, red_saturated_pct=0)
    assert pipeline._qc(pd.DataFrame([row]), S) == ["no green signal above the brightness range, so nothing was counted"]


# ---------- in the app

def entry(d):
    return json.load(open(os.path.join(d, "run_info.json")))["zstacks"][0]


def test_processing_makes_the_stack_images(app):
    d = os.path.join(app.out, "A3_P1")
    for f in (f"images/{STACK}_composite.png", f"images/{STACK}_composite_brightfield.png", f"images/{STACK}_green.png",
              f"images/{STACK}_red.png", f"raw_oriented/{STACK}.tif"):
        assert os.path.exists(os.path.join(d, f)), f
    e = entry(d)
    assert (e["slices"], e["rotation_ccw_deg"], e["like"], e["adjusted"], e["split"]) == (60, 270, "Captured", False, True)
    assert len(pd.read_csv(os.path.join(d, "summary.csv"))) == 8      # never counted as a capture
    sums, _ = zstack.add_slices(os.path.join(app.scans, "A3_P1", "ND Acquisition.nd2"))
    assert (tifffile.imread(os.path.join(d, "raw_oriented", STACK + ".tif"))[0] == core.rotate(sums["FITC"], 270)).all()


def test_stacks_are_added_to_a_folder_processed_before(app):
    """Results from before z-stacks: still done, and adding the stacks leaves counts and checks alone."""
    d = os.path.join(app.out, "A3_P1")
    info = json.load(open(os.path.join(d, "run_info.json")))
    del info["zstacks"]
    json.dump(info, open(os.path.join(d, "run_info.json"), "w"))
    for f in glob.glob(os.path.join(d, "*", "SUM_*")):
        os.remove(f)
    app.post("/api/check", folder="A3_P1", step="images", on=True)
    f = app.folder()
    assert (f["status"], f["saved"], f["stacks_missing"]) == ("done", "saved", ["ND Acquisition"])
    table = open(os.path.join(d, "summary.csv"), "rb").read()
    app.post("/api/process", folders=["A3_P1"], stacks_only=True)
    app.wait()
    f = app.folder()
    assert (f["status"], f["saved"], f["stacks_missing"]) == ("done", "unsaved", []) and f["checks"]["images"]
    assert not glob.glob(os.path.join(d, "images", "SUM_*"))          # nothing in the results until Save
    app.post("/api/save", folders=["A3_P1"])
    assert os.path.exists(os.path.join(d, "images", STACK + "_composite.png"))
    assert open(os.path.join(d, "summary.csv"), "rb").read() == table


def test_stack_brightness_is_adjusted_kept_and_reset(app):
    d = os.path.join(app.out, "A3_P1")
    path = os.path.join(d, "images", STACK + "_composite.png")
    saved, tif = open(path, "rb").read(), open(os.path.join(d, "raw_oriented", STACK + ".tif"), "rb").read()
    new = {"FITC": [5000, 60000], "TRITC": [18921, 64569]}
    r = app.post("/api/zstack", folder="A3_P1", file=STACK, ranges=new)
    assert r["saved"] == "unsaved" and r["zstacks"][0]["display"] == new and r["adjusted"] == 0
    assert open(path, "rb").read() == saved                           # only the working copy changed
    work = os.path.join(app.out, ".cellpipe_work", "A3_P1")
    assert open(os.path.join(work, "images", STACK + "_composite.png"), "rb").read() != saved
    green = os.path.join(work, "images", STACK + "_green.png")
    assert open(green, "rb").read() != open(os.path.join(d, "images", STACK + "_green.png"), "rb").read()   # alone, adjusted too
    app.post("/api/process", folders=["A3_P1"])                       # processing again keeps the adjustment
    app.wait()
    assert entry(work)["display"] == new
    r = app.post("/api/zstack", folder="A3_P1", file=STACK, ranges=None)
    assert not r["zstacks"][0]["adjusted"]
    assert open(os.path.join(work, "images", STACK + "_composite.png"), "rb").read() == saved
    assert open(os.path.join(d, "raw_oriented", STACK + ".tif"), "rb").read() == tif


def test_bad_stack_range_is_refused(app):
    for ranges in ({"FITC": [10, 5]}, {}, {"FITC": ["x", 1]}):
        assert app.call("/api/zstack", {"folder": "A3_P1", "file": STACK, "ranges": ranges})[0] == 400
    assert app.call("/api/zstack", {"folder": "A3_P1", "file": "Captured", "ranges": None})[0] == 400


# ---------- single slices

def pixels(jpeg):
    return np.asarray(Image.open(io.BytesIO(jpeg))).astype(int)


def test_a_slice_is_the_recorded_plane_turned_like_the_sum():
    need(MANUAL)
    path = os.path.join(MANUAL, "ND Acquisition.nd2")
    with nd2.ND2File(path) as f:
        green, red, td = np.array(f.read_frame(20))
    ranges = {"FITC": [500, 3600], "TRITC": [1000, 3100]}
    want = np.dstack([core.to8(core.rotate(a, 90), *ranges[c]) for c, a in (("TRITC", red), ("FITC", green))]).astype(int)
    got = pixels(zstack.slice_image(path, 20, 90, ranges, False))
    assert got.shape == (1024, 1024, 3) and abs(got[..., :2] - want).mean() < 1      # jpeg, so not to the digit
    over = pixels(zstack.slice_image(path, 20, 90, ranges, True))
    grey = zstack.brightfield(core.rotate(td, 90))
    assert abs(over[..., 2] - grey).mean() < 2
    only = pixels(zstack.slice_image(path, 20, 90, {"FITC": [500, 3600]}, False))
    assert only[..., 0].mean() < 1


def test_depth_in_the_gel():
    assert zstack.depth_factor(0.45, 1.0) == pytest.approx(1.37, abs=0.01)          # the dry 10x lens
    assert zstack.depth_factor(1.15, 1.33) == pytest.approx(1, abs=0.03)            # in water
    assert zstack.depth_factor(1.4, 1.515) == zstack.depth_factor(None, None) == 1  # oil at full aperture, or not known


def test_the_app_serves_slices_only_from_the_stack_of_the_sum(app):
    stack = lambda: app.get("/api/folder/A3_P1")["zstacks"][0]
    z = stack()
    assert z["depth_factor"] == pytest.approx(1.37, abs=0.01)
    q = dict(folder="A3_P1", file=z["file"], over=1, z=0, FITC="500,3600", TRITC="1000,3100")
    url = lambda q: "/api/slice?" + urllib.parse.urlencode(q)
    with urllib.request.urlopen(f"http://127.0.0.1:{app.port}{url(q)}") as r:
        assert r.headers["Content-Type"] == "image/jpeg" and pixels(r.read()).shape == (1024, 1024, 3)
    for bad in (dict(z=z["slices"]), dict(z=-1), dict(z="x"), dict(FITC="9,9"), dict(file="other"), dict(folder="other")):
        assert app.call(url({**q, **bad}))[0] == 404
    path = os.path.join(app.scans, "A3_P1", z["source"][0])
    assert os.path.islink(path)
    os.remove(path)
    assert stack()["depth_factor"] is None and app.call(url(q))[0] == 404
    with open(path, "wb") as f:
        f.write(b"another file")
    assert stack()["depth_factor"] is None


def test_brightfield_is_adjusted_kept_and_reset(app):
    d, work = os.path.join(app.out, "A3_P1"), os.path.join(app.out, ".cellpipe_work", "A3_P1")
    img = lambda f, end: np.asarray(Image.open(os.path.join(f, "images", STACK + end + ".png")).convert("RGB")).astype(int)
    before, std = entry(d), zstack.standard(60)
    assert "TD" not in before["display"]
    r = app.post("/api/zstack", folder="A3_P1", file=STACK, ranges={**std, "TD": [60, 200]})["zstacks"][0]
    assert r["adjusted"] and r["display"]["TD"] == [60, 200]
    assert (img(work, "_composite") == img(d, "_composite")).all() and not (img(work, "_composite_brightfield") == img(d, "_composite_brightfield")).all()
    blue = lambda f: img(f, "_composite_brightfield")[..., 2]       # only brightfield has blue
    assert abs(blue(work) - np.clip((blue(d) - 60) * 255 / 140, 0, 255)).max() <= 2
    app.post("/api/process", folders=["A3_P1"])         # processing again keeps it
    app.wait()
    assert entry(work)["display"]["TD"] == [60, 200]
    r = app.post("/api/zstack", folder="A3_P1", file=STACK, ranges={**std, "TD": [0, 255]})["zstacks"][0]
    assert not r["adjusted"] and r["display"] == before["display"]      # as in results from before
    assert (img(work, "_composite_brightfield") == img(d, "_composite_brightfield")).all()


def test_brightfield_of_a_slice(app):
    q = dict(folder="A3_P1", file=STACK, z=30, over=1, FITC="500,3600", TRITC="1000,3100")
    get = lambda **kw: np.asarray(Image.open(io.BytesIO(urllib.request.urlopen(f"http://127.0.0.1:{app.port}/api/slice?" + urllib.parse.urlencode({**q, **kw})).read()))).astype(int)
    assert (get() == get(TD="0,255")).all() and get(TD="0,100").mean() > get().mean() + 20 and get(over=0, TD="0,100").mean() < get().mean()


def test_a_sum_from_before_1_6_1_shows_green_and_red_without_writing_them(app):
    d = os.path.join(app.out, "A3_P1")
    green = os.path.join(d, "images", STACK + "_green.png")
    made = open(green, "rb").read()
    os.remove(green)
    os.remove(os.path.join(d, "images", STACK + "_red.png"))
    get = lambda end: urllib.request.urlopen(f"http://127.0.0.1:{app.port}/rev/A3_P1/images/{urllib.parse.quote(STACK)}{end}.png").read()
    assert np.array_equal(np.asarray(Image.open(io.BytesIO(get("_green")))), np.asarray(Image.open(io.BytesIO(made))))
    assert np.asarray(Image.open(io.BytesIO(get("_red"))))[..., 1:].max() == 0      # red only
    assert not os.path.exists(green)                                                  # drawn, not written
    with pytest.raises(urllib.error.HTTPError):
        get("_blue")


def test_green_and_red_of_an_old_sum_fail_safely(app):
    """No red recorded, no saved sums, or a name that isn't a z-stack: 404, and nothing is written."""
    d = os.path.join(app.out, "A3_P1")
    for end in ("_green", "_red"):
        os.remove(os.path.join(d, "images", STACK + end + ".png"))
    before = sorted(os.listdir(os.path.join(d, "images")))

    def status(path):
        try:
            return urllib.request.urlopen(f"http://127.0.0.1:{app.port}/rev/A3_P1/{urllib.parse.quote(path)}").status
        except urllib.error.HTTPError as e:
            return e.code
    for bad in ("images/SUM_nope_green.png", "images/SUM_x/../../run_info_green.png", f"images/{STACK}_green.tif"):
        assert status(bad) == 404, bad
    with open(os.path.join(d, "run_info.json")) as fh:
        info = json.load(fh)
    info["zstacks"][0]["channels"].remove("TRITC")                   # as a green-only stack
    with open(os.path.join(d, "run_info.json"), "w") as fh:
        json.dump(info, fh)
    assert status(f"images/{STACK}_red.png") == 404
    os.remove(os.path.join(d, "raw_oriented", STACK + ".tif"))       # the sums are gone
    assert status(f"images/{STACK}_green.png") == 404
    assert sorted(os.listdir(os.path.join(d, "images"))) == before
