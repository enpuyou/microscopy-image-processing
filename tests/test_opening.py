"""Opening an experiment: scans that vanish meanwhile, slow drives, and choosing another folder instead."""
import os
import threading
import time

import pytest

from cellpipe import core, pipeline, survey


@pytest.fixture
def program(monkeypatch, tmp_path):
    """The app's module on folders of its own, with files that are read without being scans."""
    import app
    for i in (1, 2, 3):
        os.makedirs(tmp_path / "scans" / f"WT{i}_P1")
        for n in ("Captured", "Captured 1"):
            (tmp_path / "scans" / f"WT{i}_P1" / f"{n}.nd2").write_bytes(b"x")
    monkeypatch.setattr(app, "CONFIG", str(tmp_path / "config.json"))
    for k, v in dict(input=str(tmp_path / "scans"), output=str(tmp_path / "results"), recent=[]).items():
        monkeypatch.setitem(app.config, k, v)
    app._recent.clear()
    monkeypatch.setattr(survey, "_cache", {})
    monkeypatch.setattr(survey, "_read", lambda p: dict(kind="image", channels=["FITC"], x=0, y=0, when=None))
    yield app
    survey.only_while(lambda: True)


def test_scans_that_vanish_are_not_remembered_as_broken(program, monkeypatch, tmp_path):
    f = str(tmp_path / "scans" / "WT1_P1" / "Captured.nd2")

    def gone(p):
        os.remove(p)
        raise ValueError("cut off")
    monkeypatch.setattr(survey, "_read", gone)
    with pytest.raises(FileNotFoundError):
        survey.read(f)
    assert not survey._cache


def test_a_drive_that_was_pulled_out_is_not_a_broken_scan(program, monkeypatch, tmp_path):
    f = str(tmp_path / "scans" / "WT1_P1" / "Captured.nd2")
    monkeypatch.setattr(survey, "_read", lambda p: (_ for _ in ()).throw(OSError(5, "Input/output error")))
    with pytest.raises(FileNotFoundError):
        survey.read(f)
    monkeypatch.setattr(survey, "_read", lambda p: (_ for _ in ()).throw(ValueError("not a scan")))
    assert survey.read(f)["kind"] == "unreadable"       # this one is there, and broken


def test_the_scan_folder_is_removed_while_it_is_read(program, monkeypatch, tmp_path):
    import shutil

    def read(p):
        shutil.rmtree(tmp_path / "scans", ignore_errors=True)
        raise FileNotFoundError(2, "gone", p)
    monkeypatch.setattr(survey, "_read", read)
    assert program.scans() == {}


def test_asked_for_twice_at_once_the_scans_are_read_once(program, monkeypatch):
    reads = []
    monkeypatch.setattr(survey, "_read", lambda p: reads.append(p) or time.sleep(0.2) or dict(kind="image", channels=["FITC"]))
    got = []
    ts = [threading.Thread(target=lambda: got.append(len(program.scans()))) for _ in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert got == [3] * 4 and len(reads) == 6


def test_how_far_it_is(program, tmp_path):
    seen = []
    real = survey.doing
    survey.doing = lambda *a: seen.append(a) or real(*a)
    try:
        assert len(pipeline.find_scan_folders(str(tmp_path / "scans"))) == 3
    finally:
        survey.doing = real
    assert seen[0] == ("look",) and ("read", 0, 6) in seen and seen[-2:] == [("read", 6, 6), ("check",)]


def test_reading_stops_when_other_folders_are_opened(program, monkeypatch, tmp_path):
    """Also if the drive doesn't answer at all."""
    release = threading.Event()
    monkeypatch.setattr(survey, "_read", lambda p: release.wait(20) and dict(kind="image"))
    wanted, ended = [True], []

    def ask():
        survey.only_while(lambda: wanted[0])
        try:
            program.scans()
        except survey.Stopped:
            ended.append(time.monotonic())
    ts = [threading.Thread(target=ask) for _ in range(2)]       # one reads, one waits for it
    for t in ts:
        t.start()
    time.sleep(0.5)
    t0, wanted[0] = time.monotonic(), False
    for t in ts:
        t.join(5)
    release.set()
    assert len(ended) == 2 and max(ended) - t0 < 2


def test_a_drive_that_does_not_answer_keeps_nobody_waiting(program):
    t = time.monotonic()
    assert program.answers(lambda: time.sleep(5) or True, 0.2) is None and time.monotonic() - t < 1
    assert program.answers(lambda: True)


def test_side_by_side_keeps_the_order_and_passes_errors_on():
    assert survey.side_by_side(lambda x: time.sleep(0.01 * (5 - x)) or x * 2, range(5), "read") == [0, 2, 4, 6, 8]
    with pytest.raises(ZeroDivisionError):
        survey.side_by_side(lambda x: 1 / x, [1, 0], "read")


def test_closing_an_experiment_keeps_it_in_past_scans(app):
    c = app.get("/api/state")["config"]
    app.post("/api/config", input="", output="")
    now = app.get("/api/state", fresh=1)
    assert now["config"]["input"] == now["config"]["output"] == "" and not now["input_missing"]
    assert [(r["input"], r["output"]) for r in app.get("/api/recent")["list"]] == [(c["input"], c["output"])]
    assert os.path.isdir(c["output"]) and core.matching(c["output"], "*", "run_info.json")
    assert app.get("/api/far").keys() == {"name", "doing", "done", "total"}
