"""The app end to end, on a copy of one processed sample folder."""
import glob
import json
import os
import re
import shutil
import urllib.parse
import urllib.request

import pandas as pd
import pytest

PLOTS = [dict(kind="compare"), dict(kind="compare", measures="cells", style="bars", unit="folder"),
         dict(kind="compare", style="paired", split="sample"), dict(kind="profile", bands=8), dict(kind="scatter")]


def reset_dates(app):
    for f in glob.glob(os.path.join(app.scans, "A3_P1", "*.nd2")):
        os.utime(f, (1577836800, 1577836800))


def results_only(app):
    app.post("/api/config", input="", output=app.out)
    assert app.get("/api/state")["results_only"]


# ---------- processing and saving

def test_processed_and_saved(app):
    f = app.folder()
    assert (f["status"], f["saved"], f["n"], f["cuts"]) == ("done", "saved", 8, 2)
    t = pd.read_csv(os.path.join(app.out, "A3_P1", "summary.csv"))
    assert len(t) == 8
    assert (t["live_px"] + t["dead_px"] <= t["total_pixels"]).all() and t["live_px"].sum() > 0
    for name in t["file"]:
        for end in ("_composite", "_green", "_red", "_brightfield", "_outlines"):
            assert os.path.exists(os.path.join(app.out, "A3_P1", "images", f"{name}{end}.png"))
    assert os.path.exists(os.path.join(app.out, "experiment_summary.csv"))


def test_changed_settings_need_processing_again(app):
    S = app.get("/api/state")["settings"]
    S["min_size"] = 10
    app.post("/api/settings", **S)
    assert app.folder()["status"] == "outdated"


def work(app):
    return os.path.join(app.out, ".cellpipe_work", "A3_P1")


def contents(d):
    return {os.path.relpath(p, d): open(p, "rb").read() for p in glob.glob(d + "/**", recursive=True) if os.path.isfile(p)}


def test_saving_removes_the_working_copy(app):
    assert not os.path.exists(work(app))                      # saved by the fixture
    name = app.get("/api/folder/A3_P1")["summary"][0]["file"]
    saved = contents(os.path.join(app.out, "A3_P1"))
    d = app.post("/api/adjust", folder="A3_P1", file=name, ranges={"FITC": [300, 2500], "TRITC": [1000, 3100]})
    assert d["saved"] == "unsaved" and d["adjusted"] == 1
    assert contents(os.path.join(app.out, "A3_P1")) == saved  # the saved results don't change until Save
    draft = contents(work(app))
    assert app.post("/api/save", folders=["A3_P1"])["saved"] == ["A3_P1"]
    f = app.folder()
    assert f["saved"] == "saved" and f["adjusted"] == 1
    assert os.listdir(os.path.dirname(work(app))) == []
    now = contents(os.path.join(app.out, "A3_P1"))
    draft.pop("run_info.json"), now.pop("run_info.json")      # gets the time it was saved
    assert now == draft


def test_failed_save_keeps_the_working_copy(app, monkeypatch):
    from cellpipe import pipeline
    final = os.path.join(app.out, "A3_P1")
    pipeline.copy_results(final, work(app))
    draft, saved = contents(work(app)), contents(final)
    build = pipeline._build_save

    def bad_build(*a):
        kept = build(*a)
        os.remove(os.path.join(a[1], "summary.csv"))
        return kept
    monkeypatch.setattr(pipeline, "_build_save", bad_build)
    with pytest.raises(OSError, match="was not saved"):
        pipeline.save_folder(work(app), final, "x")
    assert contents(work(app)) == draft and contents(final) == saved


# ---------- recognising scans

def test_new_file_dates_dont_count_as_changed(app):
    app.post("/api/check", folder="A3_P1", step="positions", on=True)
    reset_dates(app)
    f = app.folder()
    assert f["status"] == "done" and f["checks"]["positions"]


def test_missing_scan_counts_as_changed(app):
    app.post("/api/check", folder="A3_P1", step="positions", on=True)
    os.remove(os.path.join(app.scans, "A3_P1", "Captured 7.nd2"))
    f = app.folder()
    assert f["status"] == "outdated" and not f["checks"]["positions"]


# ---------- checks

def test_check_and_undo(app):
    f = app.post("/api/check", folder="A3_P1", step="images", on=True)
    assert f["checks"]["images"] and f["checked_at"]["images"]
    f = app.post("/api/check", folder="A3_P1", step="images", on=False)
    assert not f["checks"]["images"] and f["checked_at"]["images"] is None


# ---------- plots

@pytest.mark.parametrize("opts", PLOTS, ids=lambda o: "-".join(str(v) for v in o.values()))
def test_plot_draws(app, opts):
    r = app.plot(**opts)
    assert "<svg" in r["svg"] and r["folders"] == ["A3_P1"] and r["table"]


@pytest.mark.parametrize("opts", [dict(kind="compare", style="paired"), dict(kind="profile"), dict(kind="scatter"),
                                  dict(kind="scatter", by="capture", folder="A3_P1")],
                         ids=["paired", "profile", "scatter", "captures"])
def test_legend_on_the_side_widens_the_figure(app, opts):
    def width(**o):
        return float(re.search(r'<svg[^>]*? width="([\d.]+)pt"', app.plot(**o)["svg"]).group(1))
    assert width(**opts, legend="side") > width(**opts) + 20


@pytest.mark.parametrize("opts", [dict(kind="compare", style="bars"), dict(kind="compare", style="paired"),
                                  dict(kind="profile")], ids=["bars", "paired", "profile"])
def test_chosen_colors_are_used_and_can_be_reset(app, opts):
    standard = app.plot(**opts)
    f = app.post("/api/figure", colors={"A": {"live": "#123ABC", "dead": "red"}})
    assert f == {"colors": {"A": {"live": "#123abc"}}}          # anything but a #rrggbb color is dropped
    r = app.plot(**opts)
    assert r["colors"]["A"] == {"live": "#123abc", "dead": standard["colors"]["A"]["dead"]}
    assert "#123abc" in r["svg"] and "#123abc" not in standard["svg"]
    assert r["table"] == standard["table"]                       # colors never change the numbers
    app.post("/api/figure")
    assert app.plot(**opts)["colors"] == standard["colors"]


def test_save_plot_in_chosen_formats(app):
    opts = dict(kind="compare")
    assert not (app.plot(**opts)["saved_as"] or {}).get("saved")
    app.post("/api/plot/save", opts=opts, name="Fig 1", formats=["png", "pdf"], panels=False)
    files = {f for f in os.listdir(os.path.join(app.out, "plots")) if not f.startswith(".")}
    assert files == {"Fig 1.png", "Fig 1.pdf", "Fig 1.csv"}
    assert app.plot(**opts)["saved_as"]["state"] == "saved"
    assert [p["name"] for p in app.get("/api/plots/saved")] == ["Fig 1"]


@pytest.mark.parametrize("noted", [True, False], ids=["drawing", "numbers"])     # False: saved by an earlier version
def test_a_saved_plot_counts_as_changed_only_if_it_looks_different(app, noted):
    opts, state = dict(kind="compare"), lambda: app.plot(kind="compare")["saved_as"]["state"]
    app.post("/api/plot/save", opts=opts, name="Fig 1", formats=["png"], panels=False)
    note = os.path.join(app.out, "plots", ".cellpipe", "Fig 1.json")
    e = json.load(open(note))
    if not noted:
        e.pop("drawing")
        json.dump(e, open(note, "w"))
    app.post("/api/process", folders=["A3_P1"])                  # the same counts again
    app.wait()
    app.post("/api/save", folders=["A3_P1"])
    assert state() == "saved"
    if noted:
        app.post("/api/figure", titles={"another plot": "Title"})       # a setting of another plot
        assert state() == "saved"
        app.post("/api/figure", colors={"A": {"live": "#123abc"}})      # the same numbers in another color
        assert state() == "changed"
        app.post("/api/figure")
    app.post("/api/adjust", folder="A3_P1", file="Captured", ranges={"FITC": [900, 3000], "TRITC": [1000, 3100]})
    app.post("/api/save", folders=["A3_P1"])
    assert state() == "changed"


def test_the_counted_view_shows_what_the_summary_counts(app):
    import io

    import numpy as np
    from PIL import Image

    def pixels(file):
        with urllib.request.urlopen(f"http://127.0.0.1:{app.port}/api/counted?" + urllib.parse.urlencode(dict(folder="A3_P1", file=file))) as r:
            a = np.array(Image.open(io.BytesIO(r.read())))
        return int((a == 255).all(2).sum()), int(((a[..., 0] == 255) & (a[..., 1] == 0)).sum())
    app.post("/api/adjust", folder="A3_P1", file="Captured", ranges={"FITC": [900, 3000], "TRITC": [1000, 3100]})
    for r in app.get("/api/folder/A3_P1")["summary"]:
        assert pixels(r["file"]) == (r["live_px"], r["dead_px"]), r["file"]
    assert app.call("/api/counted?folder=A3_P1&file=x")[0] == 404
    assert app.call("/api/counted?folder=..&file=x")[0] == 404


# ---------- results folders

def test_results_of_another_experiment_are_protected(app):
    other = os.path.join(app.dir, "other")
    shutil.copytree(app.scans, other)
    status, reply = app.call("/api/config", {"input": other, "output": app.out})
    assert status == 409 and reply["owner"]
    assert app.get("/api/state")["config"]["input"] == app.scans


def test_results_without_scans_are_read_only(app):
    results_only(app)
    f = app.folder()
    assert (f["status"], f["saved"], f["n"]) == ("done", "saved", 8)
    assert len(app.get("/api/folder/A3_P1")["summary"]) == 8
    assert "<svg" in app.plot(kind="compare")["svg"]
    before = {p: os.path.getmtime(p) for p in glob.glob(app.out + "/A3_P1/**", recursive=True)}
    for path, body in (("/api/process", {"folders": ["A3_P1"]}),
                       ("/api/check", {"folder": "A3_P1", "step": "images", "on": True})):
        assert app.call(path, body)[0] == 400, path
    assert before == {p: os.path.getmtime(p) for p in glob.glob(app.out + "/A3_P1/**", recursive=True)}


def test_missing_results_folder_is_reported(app):
    shutil.rmtree(app.out)
    assert app.get("/api/state")["output_missing"]


# ---------- methods text

def test_methods_text_uses_the_recorded_settings(app):
    r = app.get("/api/methods")
    info = json.load(open(os.path.join(app.out, "A3_P1", "run_info.json")))
    lo, hi = info["settings"]["display"]["FITC"]
    assert f"green {lo}–{hi}" in r["text"] and "8 images from 1 scan folder" in r["text"]
    assert f"Python {info['versions']['python']}" in r["text"]
    assert r["notes"] == []


def test_methods_text_flags_mixed_settings(app):
    from cellpipe import methods
    shutil.copytree(os.path.join(app.out, "A3_P1"), os.path.join(app.out, "A3_P2"))
    p = os.path.join(app.out, "A3_P2", "run_info.json")
    info = json.load(open(p))
    info["settings"]["min_size"] = 25
    json.dump(info, open(p, "w"))
    r = methods.write(app.out, ["A3_P1", "A3_P2"])
    assert any("smallest particle sizes" in n for n in r["notes"])


def test_recent_experiments_are_the_other_ones(app):
    assert app.get("/api/recent") == {"total": 0, "list": []}
    other = os.path.join(os.path.dirname(app.scans), "other")
    os.makedirs(other)
    was = app.get("/api/state")["config"]
    app.post("/api/config", input=other, output="")
    r = app.get("/api/recent")["list"]
    assert [(x["input"], x["output"], x["connected"]) for x in r] == [(was["input"], was["output"], True)]
    app.post("/api/config", input=was["input"], output=was["output"], force=True)       # back, with everything as it was
    assert [x["input"] for x in app.get("/api/recent")["list"]] == [other] and app.folder()["status"] == "done"
