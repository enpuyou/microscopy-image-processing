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
    open(os.path.join(d, "images", "Captured_green.png"), "w").close()
    json.dump(dict(settings={}, inputs=[["Captured.nd2", 1, 1]], file_names=2, **info), open(os.path.join(d, "run_info.json"), "w"))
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


# ---------- only what changed is written

def results(d, b="blue", settings=None):
    """A processed folder with two images; b: the bytes of the second one."""
    make(d)
    put(os.path.join(d, "images", "Captured_composite.png"), "red")
    put(os.path.join(d, "images", "Captured 2_composite.png"), b)
    put(os.path.join(d, "raw_oriented", "Captured.tif"), "tiff")
    i = json.load(open(os.path.join(d, "run_info.json")))
    json.dump({**i, "settings": settings or {}}, open(os.path.join(d, "run_info.json"), "w"))
    return str(d)


def contents(d):
    return {f: open(os.path.join(d, f), "rb").read() for f in pipeline.files_in(d) if f != "run_info.json"}


def first_save(tmp_path):
    final = str(tmp_path / "out" / "A")
    r = pipeline.save_folder(results(tmp_path / "w1" / "A"), final, "1")
    assert r["kept"] == [] and "images/Captured_composite.png" in r["written"]      # nothing to keep the first time
    return final, {f: os.stat(os.path.join(final, f)) for f in pipeline.files_in(final)}


def test_a_new_brightness_writes_only_that_image(tmp_path):
    final, before = first_save(tmp_path)
    work = results(tmp_path / "w2" / "A", b="green")
    want = contents(work)
    r = pipeline.save_folder(work, final, "2")
    assert r["written"] == ["images/Captured 2_composite.png", "run_info.json"]
    assert "images/Captured_composite.png" in r["kept"] and "summary.csv" in r["kept"]
    for f in r["kept"]:                     # the same file, with its date
        now = os.stat(os.path.join(final, f))
        assert (now.st_ino, now.st_mtime) == (before[f].st_ino, before[f].st_mtime)
    assert contents(final) == want and json.load(open(os.path.join(final, "run_info.json")))["saved_token"] == "2"
    assert not os.path.exists(work)


def test_other_settings_write_everything(tmp_path):
    final, _ = first_save(tmp_path)
    r = pipeline.save_folder(results(tmp_path / "w2" / "A", settings={"min_size": 9}), final, "2")
    assert r["kept"] == []


def test_a_failure_while_saving_leaves_the_earlier_save(tmp_path, monkeypatch):
    final, _ = first_save(tmp_path)
    was = contents(final)
    work = results(tmp_path / "w2" / "A", b="green")
    calls = []

    def copy(a, b, **k):
        calls.append(a)
        if len(calls) > 1:
            raise OSError("disk full")
        return shutil.copy(a, b)
    monkeypatch.setattr(pipeline.shutil, "copy2", copy)
    with pytest.raises(OSError):
        pipeline.save_folder(work, final, "2")
    assert contents(final) == was and os.path.exists(os.path.join(work, "summary.csv"))
    assert sorted(os.listdir(os.path.dirname(work))) == ["A"]      # nothing half-made left beside it


def test_without_hard_links_the_same_files_are_copied(tmp_path, monkeypatch):
    final, before = first_save(tmp_path)
    work = results(tmp_path / "w2" / "A", b="green")
    want = contents(work)

    def no(a, b):
        raise OSError("not on this disk")
    monkeypatch.setattr(pipeline.os, "link", no)
    r = pipeline.save_folder(work, final, "2")
    assert r["written"] == ["images/Captured 2_composite.png", "run_info.json"] and contents(final) == want
    assert os.stat(os.path.join(final, "images", "Captured_composite.png")).st_mtime == before["images/Captured_composite.png"].st_mtime


def test_choices_for_single_scans_still_keep_the_same_files(tmp_path):
    final, _ = first_save(tmp_path)
    r = pipeline.save_folder(results(tmp_path / "w2" / "A", settings={"scans": {"A": {"Captured 9": {"turn": 90}}}, "ignore": {"A": ["x"]}}), final, "2")
    assert "images/Captured_composite.png" in r["kept"]


def test_an_earlier_save_is_never_lost_when_the_swap_and_its_undo_fail(tmp_path, monkeypatch):
    """Windows: another program holds a file, so moving the new save in fails, and so does putting the earlier one
    back. The earlier save is then only beside the results; the next save must put it back, never delete it."""
    final, _ = first_save(tmp_path)
    was = contents(final)
    work = results(tmp_path / "w2" / "A", b="green")
    want, old = contents(work), os.path.join(os.path.dirname(work), ".A.old")
    real, held = os.rename, [True]

    def rename(a, b):
        if held[0] and os.path.abspath(b) == os.path.abspath(final):
            raise PermissionError("in use")
        return real(a, b)
    monkeypatch.setattr(pipeline.os, "rename", rename)
    monkeypatch.setattr(pipeline.time, "sleep", lambda s: None)
    with pytest.raises(OSError, match="safe in"):
        pipeline.save_folder(work, final, "2")
    assert not os.path.exists(final) and contents(old) == was and os.path.exists(os.path.join(work, "summary.csv"))
    held[0] = False                                         # the other program let go
    pipeline.save_folder(work, final, "2")                  # puts the earlier save back first, then saves
    assert contents(final) == want and not os.path.exists(old)
    assert json.load(open(os.path.join(final, "run_info.json")))["saved_token"] == "2"


def test_while_the_earlier_save_cant_be_put_back_nothing_is_deleted(tmp_path, monkeypatch):
    final, _ = first_save(tmp_path)
    was = contents(final)
    old = os.path.join(str(tmp_path / "w2"), ".A.old")
    os.makedirs(os.path.dirname(old))
    os.rename(final, old)                                    # as a failed swap leaves it
    work = results(tmp_path / "w2" / "A", b="green")
    monkeypatch.setattr(pipeline, "_rename", lambda a, b, tries=5: (_ for _ in ()).throw(PermissionError("in use")))
    with pytest.raises(OSError, match="couldn't be put back"):
        pipeline.save_folder(work, final, "2")
    assert contents(old) == was                              # still there, untouched


def test_a_held_file_is_tried_again(tmp_path, monkeypatch):
    real, n = os.rename, []

    def rename(a, b):
        n.append(1)
        if len(n) < 3:
            raise PermissionError("in use")
        return real(a, b)
    monkeypatch.setattr(pipeline.os, "rename", rename)
    monkeypatch.setattr(pipeline.time, "sleep", lambda s: None)
    (tmp_path / "a").mkdir()
    pipeline._rename(str(tmp_path / "a"), str(tmp_path / "b"))
    assert len(n) == 3 and (tmp_path / "b").is_dir()
