"""Colonies in a z-stack: found on a made-up stack with known spheres, then through the app on a real one."""
import json
import math
import os
import time
from types import SimpleNamespace as NS

import numpy as np
import pandas as pd
import pytest

from cellpipe import colonies

UM, STEP, SIZE, SLICES = 2.0, 4.0, 200, 40


def ball(x, y, z, r):
    """A sphere, position in px and slices, radius in um."""
    zz, yy, xx = np.ogrid[:SLICES, :SIZE, :SIZE]
    return ((xx - x) * UM) ** 2 + ((yy - y) * UM) ** 2 + ((zz - z) * STEP) ** 2 <= r * r


@pytest.fixture
def stack(monkeypatch):
    """measure() on arrays instead of a scan: stack({"FITC": volume, ...}, ...)."""
    def run(ch, **kw):
        a = np.stack(list(ch.values()), axis=1)

        class Scan:
            metadata = NS(channels=[NS(channel=NS(name=c)) for c in ch])
            sizes = {"Z": len(a)}
            attributes = NS(bitsPerComponentSignificant=12)
            voxel_size = staticmethod(lambda: NS(x=UM, y=UM, z=STEP))
            __init__ = lambda self, path: None
            __enter__ = lambda self: self
            __exit__ = lambda self, *e: None
            read_frame = lambda self, i: a[i]
        monkeypatch.setattr(colonies.nd2, "ND2File", Scan)
        return colonies.measure("made up", kw.pop("rotation", 0), STEP, **kw)
    return run


def gel(seed=0):
    return np.random.default_rng(seed).normal(20, 4, (SLICES, SIZE, SIZE)).clip(0)


def scan(*balls):
    v = gel()
    for b, light in balls:
        v[b] = light
    return v.astype(np.uint16)


def test_a_sphere_has_its_size_depth_and_volume(stack):
    m = stack({"FITC": scan((ball(80, 120, 20, 40), 2000))})
    (c,) = m["colonies"]
    assert c["across_um"] == pytest.approx(80, abs=5) and c["length_to_width"] == pytest.approx(1, abs=.1)
    assert c["volume_um3"] == pytest.approx(4 / 3 * math.pi * 40 ** 3, rel=.2)
    assert (c["x_px"], c["y_px"]) == pytest.approx((80, 120), abs=1) and c["slice"] == 21
    assert (c["depth_from_um"], c["depth_to_um"]) == pytest.approx((40, 120), abs=2 * STEP)
    assert c["complete"] and "dead_pct" not in c
    assert m["views"][0].shape == (colonies.VIEW, 2 * colonies.VIEW, 3)


def test_a_dim_colony_is_as_large_as_a_bright_one(stack):
    """Light from deep in the gel arrives dimmer, so one value for all would shrink the deep ones."""
    sizes = [c["across_um"] for c in stack({"FITC": scan((ball(50, 50, 12, 30), 3000), (ball(150, 150, 28, 30), 300))})["colonies"]]
    assert len(sizes) == 2 and max(sizes) - min(sizes) < 3


def test_two_depths_at_one_place_are_two_colonies(stack):
    m = stack({"FITC": scan((ball(100, 100, 9, 24), 2000), (ball(100, 100, 30, 24), 2000))})
    assert sorted(c["slice"] for c in m["colonies"]) == [10, 31] and all(c["complete"] for c in m["colonies"])


def test_specks_and_an_empty_gel_give_nothing(stack):
    assert stack({"FITC": scan()})["colonies"] == []
    assert stack({"FITC": scan((ball(40, 40, 20, 6), 3000), (ball(90, 90, 20, 6), 3000))})["colonies"] == []


def test_cut_off_ones_are_marked(stack):
    m = stack({"FITC": scan((ball(50, 50, 1, 30), 2000), (ball(2, 150, 20, 30), 2000), (ball(150, 100, 20, 30), 2000))})
    assert sorted(c["cut_off"] for c in m["colonies"]) == ["", "image", "stack"]
    assert colonies._summary(m, .33)["complete"] == 1


def test_dead_core_or_dead_throughout(stack):
    red = gel(1)
    red[ball(60, 60, 20, 20)] = 3000                                  # the middle of the first
    red[ball(140, 140, 20, 40) & ~ball(140, 140, 20, 34)] = 3000      # the rind of the second
    green = scan((ball(60, 60, 20, 40), 2000), (ball(140, 140, 20, 40), 2000))
    m = stack({"FITC": green, "TRITC": red.astype(np.uint16)}, red_cut=1500)
    core, rind = sorted(m["colonies"], key=lambda c: c["x_px"])
    assert core["dead_pct"] == pytest.approx(100 / 8, abs=3) and core["dead_inside_pct"] > 95
    assert rind["dead_pct"] == pytest.approx(100 * (1 - .85 ** 3), abs=9) and rind["dead_inside_pct"] < 10


def test_a_dark_middle_belongs_to_the_colony(stack):
    v = scan((ball(100, 100, 20, 45), 2000))
    v[ball(100, 100, 20, 30)] = 20
    whole = stack({"FITC": scan((ball(100, 100, 20, 45), 2000))})["colonies"][0]["volume_um3"]
    (c,) = stack({"FITC": v})["colonies"]
    assert c["volume_um3"] == pytest.approx(whole, rel=.05)


def test_gel_that_glows_is_no_colony(stack):
    """Half the image glows, with a sharp rim. Only the colony in it is found."""
    v = gel()
    v[:, :, 90:] += 150
    v[ball(150, 100, 20, 30)] = 900
    (c,) = stack({"FITC": v.astype(np.uint16)})["colonies"]
    assert (c["x_px"], c["y_px"]) == pytest.approx((150, 100), abs=2) and c["across_um"] == pytest.approx(60, abs=6)


def test_a_bright_cell_does_not_shrink_the_colony_beside_it(stack):
    alone = stack({"FITC": scan((ball(100, 100, 20, 40), 300))})["colonies"]
    beside = stack({"FITC": scan((ball(100, 100, 20, 40), 300), (ball(128, 100, 20, 5), 4000))})["colonies"]
    assert len(alone) == len(beside) == 1 and abs(alone[0]["across_um"] - beside[0]["across_um"]) < 3


def test_a_dim_red_middle_belongs_to_the_colony(stack):
    green, red = scan((ball(100, 100, 20, 45), 2000)), gel(1)
    middle = ball(100, 100, 20, 36) | ball(125, 100, 20, 22)          # the green is open to one side
    green[middle] = 20
    red[middle] = 600
    (c,) = stack({"FITC": green, "TRITC": red.astype(np.uint16)}, red_cut=1500)["colonies"]
    assert c["volume_um3"] > 4 / 3 * math.pi * 45 ** 3 * .9 and c["dead_pct"] == 0


def test_a_streak_is_reported_as_long(stack):
    v = gel()
    v[15:25, 95:105, 40:160] = 2000
    (c,) = stack({"FITC": v.astype(np.uint16)})["colonies"]
    assert c["length_to_width"] > 5 and colonies._summary({"colonies": [c], "red_cut": None}, .33)["long"] == 1


def test_outlines_are_turned_with_the_image(stack):
    m = stack({"FITC": scan((ball(50, 150, 20, 30), 2000))}, rotation=90)      # counterclockwise
    (k, p), = m["outlines"][20]
    assert k == 1 and np.mean([min(p), max(p)], axis=0) == pytest.approx([150, 149], abs=16)
    c = m["colonies"][0]
    assert (c["x_px"], c["y_px"]) == pytest.approx((150, SIZE - 1 - 50), abs=1)


# ---------- in the app

STACK = "SUM_ND Acquisition"


def entry(d):
    with open(os.path.join(d, "run_info.json")) as fh:
        return json.load(fh)["zstacks"][0]


def test_colonies_are_found_saved_and_found_again(app):
    d, work = (os.path.join(app.out, *p, "A3_P1") for p in ((), (".cellpipe_work",)))
    table = open(os.path.join(d, "summary.csv"), "rb").read()
    app.post("/api/process", folders=["A3_P1"], colonies={})
    app.wait()
    f = app.folder()
    assert (f["status"], f["saved"], f["edges"]) == ("done", "unsaved", [colonies.EDGE])
    assert f["plots"] is True                                         # the plots keep using the earlier save
    assert f["changed"] == ["colonies"]                               # and says that the counts are the same
    assert not os.path.exists(os.path.join(d, "colonies"))            # nothing in the results until Save
    e = entry(work)
    t = pd.read_csv(os.path.join(work, "colonies", STACK + ".csv"))
    assert len(t) == e["colonies"]["n"] > 50 and t["complete"].sum() == e["colonies"]["complete"]
    assert e["colonies"]["red_cut"] == pd.read_csv(os.path.join(work, "summary.csv")).set_index("file")["red_threshold"][e["like"]]
    # one colony, also measured with fixed cutoffs: 53 um across, 18 to 91 um deep, dead in the middle
    assert ((t["across_um"] - 53).abs().lt(8) & (t["depth_from_um"] - 18).abs().lt(10) & (t["depth_to_um"] - 91).abs().lt(10)
            & t["dead_inside_pct"].gt(75)).any()
    shown = json.load(open(os.path.join(work, "colonies", STACK + ".json")))
    assert len(shown["colonies"]) == len(shown["boxes"]) == len(t) and set(map(int, shown["outlines"])) == set(range(60))
    assert app.get("/api/folder/A3_P1")["zstacks"][0]["colonies_file"]

    app.post("/api/save", folders=["A3_P1"])
    assert open(os.path.join(d, "summary.csv"), "rb").read() == table     # the counts of the captures are untouched
    assert len(pd.read_csv(os.path.join(app.out, "experiment_colonies.csv"))) == len(t)

    app.post("/api/process", folders=["A3_P1"], colonies={"file": STACK, "edge": 0.5})
    app.wait()
    assert entry(work)["colonies"]["edge"] == 0.5
    app.post("/api/process", folders=["A3_P1"])                       # processing again keeps the choice
    app.wait()
    assert entry(work)["colonies"]["edge"] == 0.5
    assert app.folder()["changed"] == ["colonies"]
    app.post("/api/adjust", folder="A3_P1", file="Captured", ranges={"FITC": [900, 3000], "TRITC": [1000, 3100]})
    assert app.folder()["changed"] == ["counts", "brightness", "colonies"]
    app.post("/api/save", folders=["A3_P1"])
    assert app.folder()["changed"] == []


def test_checks_stay_unless_the_result_changes(app):
    app.post("/api/check", folder="A3_P1", step="images", on=True)
    app.post("/api/seen", folder="A3_P1", file="Captured")
    app.post("/api/process", folders=["A3_P1"], colonies={})          # colonies are found beside what was checked
    app.wait()
    assert app.folder()["checks"]["images"] and app.folder()["seen"] == ["Captured"]
    was = app.folder()["version"]
    time.sleep(1)
    app.post("/api/process", folders=["A3_P1"])                       # the same images and counts again
    app.wait()
    f = app.folder()
    assert f["version"] != was and f["checks"]["images"] and f["seen"] == ["Captured"]
    app.post("/api/setup", range=[700, 3600], red=[1000, 3100])
    app.post("/api/process", folders=["A3_P1"])                       # other counts: to be looked at again
    app.wait()
    assert not app.folder()["checks"]["images"] and app.folder()["seen"] == []


def test_bad_requests_for_colonies_are_refused(app):
    for c in ({"edge": 0.9}, {"edge": "x"}, {"file": "Captured"}, 3):
        assert app.call("/api/process", {"folders": ["A3_P1"], "colonies": c})[0] == 400, c
    assert not app.get("/api/state")["job"]["running"]


def test_a_stack_that_is_gone_is_reported(tmp_path):
    json.dump({"folder": "x", "settings": {"display": {}}, "zstacks": [{"file": "SUM_a", "source": ["a.nd2", 1]}]},
              open(tmp_path / "run_info.json", "w"))
    pd.DataFrame({"file": ["Captured"]}).to_csv(tmp_path / "summary.csv", index=False)
    assert colonies.add_to_folder(str(tmp_path), str(tmp_path), {"SUM_a": .33}) == {}
    assert entry(str(tmp_path))["colonies"]["error"]
