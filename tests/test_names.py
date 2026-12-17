"""The plain file names of 1.6 (Captured 1_green.png), and results from before with the old ones (Captured 1_C1.png)."""
import json
import os
import urllib.request

from cellpipe import core, pipeline

LOOK = {"FITC": [300, 2500], "TRITC": [1000, 3100]}
STACK = "SUM_ND Acquisition"
OLD = ("_C1.png", "_C2.png", "_TD.png", "_C1.csv", "_C2.csv")


def get(app, path):
    with urllib.request.urlopen(f"http://127.0.0.1:{app.port}{path.replace(' ', '%20')}") as r:
        return r.read()


def make_old(d):
    """Turn a saved folder into one saved before 1.6: the old names, no "file_names". Returns {name now: name then}."""
    names, moves = pipeline.result_names(d), {}
    for sub, pairs in core.RENAMED.items():
        for f in os.listdir(os.path.join(d, sub)):
            for new, old in pairs:
                if f.endswith(new) and f[:-len(new)] in names:
                    moves[f"{sub}/{f}"] = f"{sub}/{f[:-len(new)]}{old}"
                    break
    for a, b in moves.items():
        os.rename(os.path.join(d, a), os.path.join(d, b + ".x"))
    for b in moves.values():
        os.rename(os.path.join(d, b + ".x"), os.path.join(d, b))
    p = os.path.join(d, "run_info.json")
    info = json.load(open(p))
    del info["file_names"]
    info["files"] = sorted(moves.get(f, f) for f in info["files"])
    json.dump(info, open(p, "w"))
    return moves


def test_processing_and_saving_write_the_new_names(app):
    d = os.path.join(app.out, "A3_P1")
    files = pipeline.files_in(d)
    a = app.get("/api/folder/A3_P1")["summary"][0]["file"]
    for f in (f"images/{a}_composite.png", f"images/{a}_green.png", f"images/{a}_red.png", f"images/{a}_brightfield.png",
              f"images/{a}_outlines.png", f"particles/{a}_green.csv", f"particles/{a}_red.csv",
              f"images/{STACK}_composite.png", f"images/{STACK}_composite_brightfield.png"):
        assert f in files, f
    assert not [f for f in files if f.endswith(OLD) or f == f"images/{a}.png" or f == f"images/{STACK}.png"]
    info = json.load(open(os.path.join(d, "run_info.json")))
    assert info["file_names"] == core.FILE_NAMES and set(info["files"]) == files


def test_results_from_before_are_shown_plotted_changed_and_saved_with_the_new_names(app):
    d = os.path.join(app.out, "A3_P1")
    plot_before = app.plot(kind="scatter", by="capture", folder="A3_P1")["svg"]
    pics = {f: open(os.path.join(d, f), "rb").read() for f in pipeline.files_in(d) if f.startswith("images/")}
    moves = make_old(d)
    assert moves[f"images/{STACK}_composite.png"] == f"images/{STACK}.png"
    assert moves[f"images/{STACK}_composite_brightfield.png"] == f"images/{STACK}_composite.png"
    a = app.get("/api/folder/A3_P1")["summary"][1]["file"]
    # shown: asked for by the names now, each picture is the one it was, also where an old name means something else
    for new in (f"{a}_composite", f"{a}_green", f"{a}_brightfield", f"{STACK}_composite", f"{STACK}_composite_brightfield"):
        assert get(app, f"/rev/A3_P1/images/{new}.png") == pics[f"images/{new}.png"], new
    assert get(app, f"/saved/A3_P1/images/{STACK}_composite_brightfield.png") == pics[f"images/{STACK}_composite_brightfield.png"]
    assert get(app, f"/api/thumb?folder=A3_P1&file={a}_brightfield")[:2] == b"\xff\xd8"
    d0 = app.get("/api/folder/A3_P1")
    assert d0["files_saved"] and d0["files_old_names"] and f"images/{STACK}_composite.png" in d0["files"]
    # plotted, with the methods text
    assert app.plot(kind="scatter", by="capture", folder="A3_P1")["svg"] == plot_before
    assert "8 images from 1 scan folder" in app.get("/api/methods")["text"]
    # changed, and put back
    app.post("/api/adjust", folder="A3_P1", file=a, ranges=LOOK)
    work = os.path.join(app.out, ".cellpipe_work", "A3_P1")
    assert core.file_names(work) == core.FILE_NAMES and not [f for f in pipeline.files_in(work) if f.endswith(OLD)]
    x, = app.get("/api/folder/A3_P1")["differences"]
    assert x["file"] == a and x["undo"]
    assert get(app, f"/api/thumb?folder=A3_P1&file={a}_composite&saved=1") != get(app, f"/api/thumb?folder=A3_P1&file={a}_composite")
    assert app.post("/api/undo", folder="A3_P1", file=a)["differences"] == []
    # saved again: the new names, nothing of the old ones left, none of them taken for files someone added
    app.post("/api/adjust", folder="A3_P1", file=a, ranges=LOOK)
    r = app.post("/api/save", folders=["A3_P1"])
    assert r["saved"] == ["A3_P1"] and r["wrote"]["A3_P1"]["written"] == 1
    files = pipeline.files_in(d)
    assert set(moves) <= files and not (set(moves.values()) - set(moves)) & files
    info = json.load(open(os.path.join(d, "run_info.json")))
    assert info["file_names"] == core.FILE_NAMES and set(info["files"]) == files and pipeline.added_files(d) == set()
    for f in (f"{STACK}_composite", f"{STACK}_composite_brightfield", f"{a}_brightfield"):    # kept as they were
        assert open(os.path.join(d, "images", f + ".png"), "rb").read() == pics[f"images/{f}.png"], f


def test_an_old_working_copy_is_renamed_before_it_changes(tmp_path):
    d = tmp_path / "A"
    (d / "images").mkdir(parents=True)
    (d / "particles").mkdir()
    for f, text in (("images/Captured.png", "both"), ("images/Captured_C1.png", "green"), ("images/Captured_TD.png", "bf"),
                    ("images/SUM_x.png", "sum"), ("images/SUM_x_composite.png", "sum over bf"),
                    ("images/Captured copy.png", "mine"), ("particles/Captured_C2.csv", "red")):
        (d / f).write_text(text)
    (d / "summary.csv").write_text("file\nCaptured\n")
    (d / "run_info.json").write_text(json.dumps({"zstacks": [{"file": "SUM_x"}], "files": ["images/SUM_x.png"]}))
    assert core.file_names(str(d)) == 1
    assert core.result_file(str(d / "images" / "SUM_x_composite.png")) == str(d / "images" / "SUM_x.png")
    assert pipeline.rename_old(str(d)) == 6 and pipeline.rename_old(str(d)) == 0
    got = {f: open(os.path.join(d, f)).read() for f in pipeline.files_in(str(d)) if "/" in f}
    assert got == {"images/Captured_composite.png": "both", "images/Captured_green.png": "green", "images/Captured_brightfield.png": "bf",
                   "images/SUM_x_composite.png": "sum", "images/SUM_x_composite_brightfield.png": "sum over bf",
                   "images/Captured copy.png": "mine", "particles/Captured_red.csv": "red"}
    info = json.load(open(d / "run_info.json"))
    assert info["file_names"] == 2 and info["files"] == ["images/SUM_x_composite.png"]
    assert core.result_file(str(d / "images" / "SUM_x_composite.png")) == str(d / "images" / "SUM_x_composite.png")


def test_reveal_finds_the_file_of_the_name_now_or_the_very_file(monkeypatch, tmp_path):
    import app as program
    d = tmp_path / "out" / "A" / "images"
    d.mkdir(parents=True)
    for f in ("SUM_x.png", "SUM_x_composite.png"):
        (d / f).write_text(f)
    (d.parent / "run_info.json").write_text("{}")
    monkeypatch.setitem(program.config, "output", str(tmp_path / "out"))
    assert program.to_reveal({"path": "A/images/SUM_x_composite.png"}) == (str(d / "SUM_x.png"), None)
    assert program.to_reveal({"path": "A/images/SUM_x_composite.png", "exact": True}) == (str(d / "SUM_x_composite.png"), None)
    assert program.to_reveal({"path": "A/images"}) == (str(d), None)
    assert program.to_reveal({"path": "../elsewhere"})[1]
