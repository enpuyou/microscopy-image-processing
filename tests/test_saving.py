"""Saving replaces only an earlier save: never scans, other folders or files someone added."""
import json
import os
import shutil

import pandas as pd
import pytest

from cellpipe import pipeline


def make(d, **info):
    os.makedirs(os.path.join(d, "images"))
    pd.DataFrame([dict(file="Captured", use=True, green_count=1)]).to_csv(os.path.join(d, "summary.csv"), index=False)
    open(os.path.join(d, "images", "Captured_C1.png"), "w").close()
    json.dump(dict(settings={}, inputs=[["Captured.nd2", 1, 1]], **info), open(os.path.join(d, "run_info.json"), "w"))
    return str(d)


def put(path, text="mine"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


@pytest.mark.parametrize("what", ["Captured.nd2", "sub/Old.ND2", "counts by hand.csv"])
def test_other_folders_are_never_replaced(tmp_path, what):
    work, final = make(tmp_path / "w" / "A"), str(tmp_path / "out" / "A")
    put(os.path.join(final, what))
    with pytest.raises(ValueError, match="was not saved"):
        pipeline.save_folder(work, final, "1")
    assert open(os.path.join(final, what)).read() == "mine" and os.path.exists(os.path.join(work, "summary.csv"))


@pytest.mark.parametrize("listed", [True, False], ids=["files listed", "saved before files were listed"])
def test_added_files_stay(tmp_path, listed):
    final = str(tmp_path / "out" / "A")
    pipeline.save_folder(make(tmp_path / "w1" / "A"), final, "1")
    ri = os.path.join(final, "run_info.json")
    if not listed:
        i = json.load(open(ri))
        del i["files"]
        json.dump(i, open(ri, "w"))
    mine = ["notes.txt", "images/fiji edit.tif", "images/Captured copy.png", "mine/a.csv"]
    for f in mine:
        put(os.path.join(final, f))
    put(os.path.join(final, "images", "Captured_C2.png"), "the app's")
    if listed:
        i = json.load(open(ri))
        json.dump({**i, "files": i["files"] + ["images/Captured_C2.png"]}, open(ri, "w"))
    for n in "23":          # and again at the save after that
        work = make(tmp_path / ("w" + n) / "A")
        pipeline.save_folder(work, final, n)
        assert all(open(os.path.join(final, f)).read() == "mine" for f in mine)
        assert not os.path.exists(os.path.join(final, "images", "Captured_C2.png"))     # the app's own old file goes


def test_a_results_folder_with_scans_is_refused(app, tmp_path):
    other = tmp_path / "copy of the scans"
    put(str(other / "A3_P1" / "Captured.nd2"))
    code, r = app.call("/api/config", {"output": str(other)})[:2]
    assert code == 400 and "scans in this folder" in str(r)
    shutil.rmtree(other)


def test_a_folder_typed_with_other_capitals_is_the_same(tmp_path):
    import app as program
    (tmp_path / "Scans" / "A").mkdir(parents=True)
    if os.path.exists(tmp_path / "sCANS"):       # disks that don't care about capitals
        assert program.inside(str(tmp_path / "sCANS"), str(tmp_path / "Scans"))
    assert program.inside(str(tmp_path / "Scans" / "A"), str(tmp_path / "Scans"))
    assert not program.inside(str(tmp_path / "Scans2"), str(tmp_path / "Scans"))


def test_the_table_of_all_folders_says_how_each_was_counted(tmp_path):
    make(tmp_path / "A"), make(tmp_path / "B")
    for n, s in (("A", {"threshold": "image"}), ("B", {"threshold": "fixed", "count_from": {"FITC": 20, "TRITC": 20}, "min_size": 9})):
        i = json.load(open(tmp_path / n / "run_info.json"))
        json.dump({**i, "settings": s}, open(tmp_path / n / "run_info.json", "w"))
    pipeline.write_experiment_summary(str(tmp_path))
    t = pd.read_csv(tmp_path / "experiment_summary.csv")
    assert list(t["counted"]) == ["Fiji's method", "From 20% of full"] and list(t["smallest_px"]) == [1, 9]
