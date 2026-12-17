"""What the user sets by hand: turning a scan, using it or not, and what each folder is. And scans that the
usual rules don't cover: one channel, other objectives, folders at several levels."""
import json
import os
import shutil
import time

import numpy as np
import pandas as pd
import pytest

from cellpipe import core, pipeline, plots, survey, zstack
from conftest import SCAN, need
from test_layout import cut


# ---------- retakes by what the images share

def test_scans_next_to_each_other_at_20x_are_no_retakes():
    at = {"a": (0, 0), "b": (800, 0), "c": (1600, 0)}
    assert sum(o["use"] for o in core.spots(at, sizes=dict.fromkeys(at, 882))[0].values()) == 3
    assert sum(o["use"] for o in core.spots({"a": (0, 0), "b": (400, 0)}, sizes={"a": 882, "b": 882})[0].values()) == 1
    assert sum(o["use"] for o in core.spots({"a": (0, 0), "b": (800, 0)}, sizes={"a": 1767, "b": 1767})[0].values()) == 1


def test_newest_retake_without_times_goes_by_number():
    ori, _ = core.spots({"Captured 9": (0, 0), "Captured 10": (10, 0)})
    assert ori["Captured 10"]["use"] and not ori["Captured 9"]["use"]


def test_a_scan_on_no_cut_is_not_used_and_numbered_last():
    ori, warnings = core.orientations({"Captured 0": (90000, 0), **cut(0, 0, prefix="x"), **cut(20000, 0, prefix="y")})
    assert not ori["Captured 0"]["use"] and ori["Captured 0"]["cut"] == 2 and ori["Captured 0"]["alone"]
    assert {o["cut"] for n, o in ori.items() if n != "Captured 0"} == {0, 1} and len(warnings) == 1


# ---------- by hand, on the rules

def test_turned_and_used_by_hand():
    at = {"far": (90000, 0), **cut(0, 0)}
    ori, w = core.orientations(at)
    w = core.by_hand(ori, w, {"far": {"turn": 180}, "gone": {"turn": 90}})
    assert ori["far"]["use"] and ori["far"]["rot"] == 180 and ori["far"]["by_hand"] == "turned and used" and not w and not ori["far"]["flags"]


def test_a_retake_used_as_well():
    ori, w = core.spots({"a": (0, 0), "b": (10, 0)}, None)
    old, new = ("a", "b")
    w = core.by_hand(ori, w, {old: {"use": True}})
    assert ori[old]["use"] and ori[new]["use"] and not ori[old]["retake_of"] and not w


def test_z_stack_on_a_side_without_its_own_capture():
    at = cut(0, 0)
    ori, _ = core.orientations(at)
    n = next(iter(at))
    x, y = at.pop(n)
    rot = ori.pop(n)["rot"]
    got, like, on = core.side_of(x * 1.1, y * 1.1, at, ori)
    assert (got, like, on) == (rot, None, 0)
    assert core.side_of(x * 2, y * 2, at, ori) == (0, None, None)


# ---------- by hand, in the app

def one(app, **b):
    return app.call("/api/scan", b)


def test_by_hand_in_the_app(app):
    f = sorted(os.listdir(app.scans))[0]
    c = app.get("/api/folder/" + f)["captures"][0]
    to = (c["rot"] + 90) % 360
    code, r = one(app, folder=f, file=c["file"], turn=to)
    now = next(x for x in r["folder"]["captures"] if x["file"] == c["file"])
    assert code == 200 and now["rot"] == to and now["by_hand"] == "turned"
    app.post("/api/process", folders=[f])
    app.wait()
    t = pd.read_csv(os.path.join(app.out, ".cellpipe_work", f, "summary.csv")).set_index("file")
    assert t.loc[c["file"], "rotation_ccw_deg"] == to and t.loc[c["file"], "set_by_hand"] == "turned"
    app.post("/api/save", folders=[f])
    assert "By hand, 1 image was turned." in json.dumps(app.get("/api/methods"))
    code, r = one(app, folder=f, file=c["file"], undo=True)
    assert r["folder"]["status"] == "outdated" and r["folder"]["why"] == ["turned"] and not r["settings"]["scans"]
    assert one(app, folder=f, file="nothing", turn=90)[0] == 404
    assert one(app, folder=f, file=c["file"], turn=45)[0] == 400
    # not used, and back
    r = app.post("/api/setup", ignore=dict(folder=f, item=c["file"], on=True))
    d = app.get("/api/folder/" + f)
    assert d["left_out"] == [c["file"]] and c["file"] not in [x["file"] for x in d["captures"]]
    app.post("/api/setup", ignore=dict(folder=f, item=c["file"], on=False))
    assert app.get("/api/folder/" + f)["left_out"] == []


def test_a_choice_belongs_to_the_file_not_to_its_name(tmp_path):
    need(SCAN)
    shutil.copytree(SCAN, tmp_path / "A")
    n = next(iter(pipeline.capture_positions(str(tmp_path / "A"))))
    size = os.path.getsize(tmp_path / "A" / f"{n}.nd2")
    was = pipeline.check_layout(str(tmp_path / "A"))[0][n]["rot"]
    to = (was + 180) % 360
    assert pipeline.check_layout(str(tmp_path / "A"), chosen={n: {"size": size, "turn": to}})[0][n]["rot"] == to
    assert pipeline.check_layout(str(tmp_path / "A"), chosen={n: {"size": size + 1, "turn": to}})[0][n]["rot"] == was


# ---------- what each folder is

def test_labels_win_over_the_names_and_reach_the_plots(tmp_path):
    names = ["P1", "P2", "P3"]
    assert {g["sample"] for g in survey.read_names(names)[0].values()} == {""}        # places on one sample
    got, _ = survey.read_names(names, None, {"P2": {"sample": "2", "condition": "B"}, "other": {"sample": "9"}})
    assert got["P2"] == dict(condition="B", sample="2", day="", position="P2") and got["P1"]["sample"] == ""
    (tmp_path / "cellpipe_settings.json").write_text(json.dumps({"names": {"P": "replicate"}, "labels": {"P2": {"sample": "7"}}}))
    assert plots._choices(str(tmp_path)) == ({"P": "replicate"}, {"P2": {"sample": "7"}})


def test_only_what_differs_from_the_name_is_kept(app):
    f = sorted(os.listdir(app.scans))[0]
    is_ = survey.read_names([f])[0][f]
    r = app.post("/api/setup", labels={f: {**is_, "sample": " 42 "}, "not there": {"sample": "1"}})
    assert r["settings"]["labels"] == {f: {"sample": "42"}} and r["overview"]["names"][f]["sample"] == "42"
    assert r["overview"]["named"][f] == is_ and app.get("/api/folders")[0]["sample"] == "42"
    assert app.post("/api/setup", labels={f: is_})["settings"]["labels"] == {}


@pytest.mark.parametrize("names, one, want", [
    (["JZ9_014_1_a", "JZ9_014_1_b", "JZ9_014_2_a"], "JZ9_014_2_a", dict(condition="JZ9", sample="2", day="", position="a")),
    (["JZ9_019_A_1", "JZ9_019_A_2", "JZ9_019_B_1"], "JZ9_019_B_1", dict(condition="B", sample="1", day="", position="")),
    (["pos1", "pos2"], "pos2", dict(condition="", sample="", day="", position="pos2")),
    (["EZ_D50_P1", "LB_D60_P1", "LB_D60_P2"], "LB_D60_P2", dict(condition="LB", sample="", day="60", position="P2")),
])
def test_numbers_and_letters_are_read_by_where_they_stand(names, one, want):
    assert survey.read_names(names)[0][one] == want


# ---------- folders at several levels

def test_folders_at_several_levels(tmp_path):
    need(SCAN)
    src = os.path.join(SCAN, "Captured 1.nd2")
    for d in ("LB", "LB/P1", "EZ/P1", "EZ/P2"):
        os.makedirs(tmp_path / "x" / d, exist_ok=True)
        shutil.copy(src, tmp_path / "x" / d)
    top = str(tmp_path / "x")
    open(tmp_path / "x" / "cellpipe_source.json", "w").write("{}")        # left there by an earlier version: still scans
    assert list(pipeline.find_scan_folders(top)) == ["EZ_P1", "EZ_P2", "LB", "LB_P1"]
    assert pipeline.places(top) == ([(top + "/EZ", 2), (top + "/LB", 2)], [])
    os.makedirs(tmp_path / "x" / "done" / "raw")
    open(tmp_path / "x" / "done" / "run_info.json", "w").write("{}")
    shutil.copy(src, tmp_path / "x" / "done" / "raw")
    assert len(pipeline.find_scan_folders(top)) == 4


# ---------- one channel

def test_a_file_with_only_green(tmp_path, monkeypatch):
    class One:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def asarray(self): return np.arange(12, dtype=np.uint16).reshape(3, 4)
    real = core.nd2.ND2File
    need(SCAN)

    class File(One):
        def __init__(self, p): self.f = real(p)
        def __getattr__(self, k): return getattr(self.f, k)
        @property
        def metadata(self):
            m = self.f.metadata
            m.channels[:] = [c for c in m.channels if "FITC" in c.channel.name][:1]
            return m
    monkeypatch.setattr(core.nd2, "ND2File", File)
    ch = core.load(os.path.join(SCAN, "Captured 1.nd2"))[0]
    assert list(ch) == ["FITC"] and ch["FITC"].shape == (3, 4)


# ---------- z-stacks

def test_turning_a_finished_stack_turns_its_sum(tmp_path):
    d = str(tmp_path)
    for x in ("raw_oriented", "images/thumbs"):
        os.makedirs(os.path.join(d, x))
    sums = {"FITC": np.arange(64 * 64, dtype=np.float32).reshape(64, 64)}
    e = dict(file="SUM_z", rotation_ccw_deg=90, channels=["FITC"], um_per_px=1.0, display={"FITC": [0, 4000]}, standard={"FITC": [0, 4000]},
             note="", like="a", colonies={"n": 1})
    zstack._write_sums(d, "SUM_z", sums, 1.0)
    with open(os.path.join(d, "run_info.json"), "w") as fh:
        json.dump({"zstacks": [e]}, fh)
    e = zstack.turn_by_hand(d, "SUM_z", 180)
    assert e["rotation_ccw_deg"] == 180 and e["by_hand"] and "colonies" not in e
    assert np.array_equal(zstack.load_sums(d, e)["FITC"], np.rot90(sums["FITC"]))


# ---------- scans changed after processing

def test_a_scan_replaced_by_another_of_the_same_size_is_noticed(app):
    f = os.path.join(app.scans, "A3_P1")
    a, b = os.path.join(f, "Captured 1.nd2"), os.path.join(f, "Captured 2.nd2")
    assert os.path.getsize(a) == os.path.getsize(b) and app.folder()["status"] == "done"
    before = app.get("/api/here")["files"]
    app.post("/api/check", folder="A3_P1", step="positions", on=True)
    os.replace(a, a + "x")
    os.replace(b, a)
    os.replace(a + "x", b)
    time.sleep(1.1)
    row = app.folder()
    assert row["status"] == "outdated" and row["why"][0] == "files" and not row["checks"]["positions"]
    for _ in range(90):         # an open page is told within 9 seconds
        if app.get("/api/here")["files"] != before:
            break
        time.sleep(0.1)
    assert app.get("/api/here")["files"] != before


def test_copied_scans_and_older_results_are_the_same_scans():
    now = [["a.nd2", 5, 111, "2026-01-01T10:00:00"]]
    assert pipeline.same_files([["a.nd2", 5, 999]], now)                              # from before the time was kept
    assert pipeline.same_files([["a.nd2", 5, 999, "2026-01-01T10:00:00"]], now)       # copied: another file date
    assert not pipeline.same_files([["a.nd2", 5, 111, "2026-01-01T10:07:00"]], now)
