"""Scans or results that are offloaded (OneDrive, iCloud), gone, or can't be read."""
import errno
import json
import os
import shutil

import pytest
from test_opening import program  # noqa: F401  (a fixture)

from cellpipe import core, pipeline, survey


@pytest.fixture
def cloud(program, monkeypatch, tmp_path):  # noqa: F811
    """All scans are offloaded: reading one is written down in cloud.read, and fails while cloud.offline."""
    class Cloud:
        away, read, offline = set(), [], False
    for d, _, fs in os.walk(tmp_path / "scans"):
        Cloud.away |= {os.path.join(d, f) for f in fs}

    def fetch(p):
        if Cloud.offline:
            raise OSError(errno.ETIMEDOUT, "timed out", p)
        Cloud.away.discard(p)
        return True

    def read(p):
        Cloud.read.append(p)
        fetch(p)
        return dict(kind="image", channels=["FITC"], x=0, y=0, when=None)
    monkeypatch.setattr(survey, "is_offloaded", lambda p: p in Cloud.away)
    monkeypatch.setattr(survey, "fetch", fetch)
    monkeypatch.setattr(survey, "_read", read)
    survey.downloads(False)     # as for a page
    yield Cloud
    survey.downloads(True)


def test_opening_downloads_nothing(program, cloud):  # noqa: F811
    assert program.scans() == {} and not cloud.read
    assert program.about_scans()["offloaded"] == dict(n=6, bytes=6, unknown=6)


def test_downloading_when_asked(program, cloud):  # noqa: F811
    program.scans()
    assert program.download_scans() == 0 and not cloud.away
    assert len(program.scans()) == 3 and program.about_scans()["offloaded"] is None


def test_offline_says_how_many_are_missing(program, cloud):  # noqa: F811
    cloud.offline = True
    assert program.download_scans() == 6 and len(cloud.away) == 6


def test_scans_read_before_open_without_a_download(program, cloud):  # noqa: F811
    """Also after the app was started again."""
    program.download_scans()
    program.scans()
    n = len(cloud.read)
    cloud.away |= set(cloud.read)                   # offloaded again
    survey._cache.clear()
    program._recent.clear()
    survey.load_facts(os.path.join(os.path.dirname(program.CONFIG), program.FACTS))
    assert len(program.scans()) == 3 and len(cloud.read) == n
    assert program.about_scans()["offloaded"] == dict(n=6, bytes=6, unknown=0)


def test_a_folder_gets_its_scans_when_it_is_processed(program, cloud, tmp_path):  # noqa: F811
    said, path = [], str(tmp_path / "scans" / "WT1_P1")
    survey.downloads(True)
    program.bring("WT1_P1", path, lambda *a: said.append(a[2]))
    assert len(cloud.away) == 4 and said == ["downloading scan 1 of 2", "downloading scan 2 of 2"]
    survey._cache.clear()
    survey._cache.update({(p, 1, os.stat(p).st_mtime_ns): dict(kind="image") for p in cloud.away})
    cloud.offline = True
    with pytest.raises(ValueError, match="couldn't be downloaded"):
        program.bring("WT2_P1", str(tmp_path / "scans" / "WT2_P1"), lambda *a: None)


def test_a_picture_of_an_offloaded_scan_is_not_made(program, cloud, tmp_path):  # noqa: F811
    with pytest.raises(survey.Offloaded):
        core.load(str(tmp_path / "scans" / "WT1_P1" / "Captured.nd2"))


@pytest.mark.skipif(os.name == "nt", reason="Windows rights aren't set with chmod")
def test_a_folder_that_may_not_be_read_is_not_empty(program, tmp_path):  # noqa: F811
    d = tmp_path / "scans"
    d.chmod(0)
    try:
        assert program.scans() == {} and "Privacy & Security" in program.about_scans()["scans_problem"] \
            or os.name == "nt" or "allowed" in program.about_scans()["scans_problem"]
    finally:
        d.chmod(0o755)


def test_the_facts_are_the_same_after_they_were_kept(tmp_path, monkeypatch):
    from conftest import SCAN, need
    need(SCAN)
    p = os.path.join(SCAN, "Captured 1.nd2")
    monkeypatch.setattr(survey, "_cache", {})
    before = survey.read(p)
    survey.keep_facts(str(tmp_path / "facts.json"))
    survey._cache.clear()
    survey.load_facts(str(tmp_path / "facts.json"))
    monkeypatch.setattr(survey, "_read", lambda p: pytest.fail("read again"))
    assert survey.read(p) == before


@pytest.mark.skipif(os.name == "nt", reason="Windows rights aren't set with chmod")
def test_only_a_missing_file_is_empty(tmp_path, monkeypatch):
    f = tmp_path / "x.json"
    assert core.read_json(str(f), {}) == {}
    f.write_text('{"a": 1')
    assert core.read_json(str(f), {}) == {}
    f.write_text('{"a": 1}')
    f.chmod(0)
    with pytest.raises(core.Unread):
        core.read_json(str(f), {})
    f.chmod(0o644)


# ---------- the app itself

@pytest.mark.skipif(os.name == "nt", reason="Windows rights aren't set with chmod")
def test_results_that_can_not_be_read_are_not_empty(app):
    """They used to look as if nothing was ever processed or set, and the next click saved that."""
    app.post("/api/settings", min_size=10)
    app.post("/api/check", folder="A3_P1", step="images", on=True)
    files = [os.path.join(app.out, f) for f in ("cellpipe_settings.json", "cellpipe_checks.json")]
    before = [open(f).read() for f in files]
    for f in files:
        os.chmod(f, 0)
    try:
        for status, reply in (app.call("/api/state"), app.call("/api/setup", {"layout": "tube"}),
                              app.call("/api/check", {"folder": "A3_P1", "step": "images", "on": False})):
            assert status == 500 and "read" in reply["error"], reply
    finally:
        for f in files:
            os.chmod(f, 0o644)
    assert [open(f).read() for f in files] == before
    assert app.get("/api/state")["settings"]["min_size"] == 10 and app.folder()["checks"]["images"]


def test_past_scans_open_with_what_is_left(app):
    here = dict(input=app.scans, output=app.out, force=True)
    line = lambda: next(r for r in app.get("/api/recent", all=1)["list"] if r["output"] == app.out)
    close = lambda: app.post("/api/config", input="", output="")
    close()
    os.rename(app.scans, app.scans + "_")
    assert line()["state"] == "results" and line()["scans"] == "not there" and not line()["results"]
    app.post("/api/config", **here)
    s = app.get("/api/state")
    assert s["results_only"] and s["input_missing"]
    assert app.folder()["status"] == "done" and app.call("/api/process", {"folders": ["A3_P1"]})[0] == 400
    close()
    os.rename(app.out, app.out + "_")
    assert line()["state"] == "away" and line()["scans"] == line()["results"] == "not there"
    assert app.call("/api/config", here)[0] == 400
    os.rename(app.scans + "_", app.scans)
    assert line()["state"] == "gone" and not line()["scans"] and line()["results"] == "not there"
    os.rename(app.out + "_", app.out)
    assert line()["state"] == "ready"


def test_the_first_start_again_reads_no_scan(app):
    app.get("/api/state")
    facts = json.load(open(os.path.join(app.dir, "scan_facts.json")))
    assert len(facts["scans"]) == sum(f.endswith(".nd2") for f in os.listdir(os.path.join(app.scans, "A3_P1")))


def test_pipeline_still_finds_scans_without_being_asked_about_the_cloud(program, tmp_path):  # noqa: F811
    assert len(pipeline.find_scan_folders(str(tmp_path / "scans"))) == 3
    shutil.rmtree(tmp_path / "scans")
    with pytest.raises(FileNotFoundError):
        pipeline.find_scan_folders(str(tmp_path / "scans"))
