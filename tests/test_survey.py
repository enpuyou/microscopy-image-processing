"""What the scans are and what looks unusual in them: fixed rules on made-up metadata, no scans needed."""
import datetime
import os

import pytest

from cellpipe import core, pipeline, survey

T0 = datetime.datetime(2026, 1, 5, 10)


def scan(x=0, y=0, minute=0, **kw):
    m = dict(kind="image", channels=["FITC", "TD"], x=x, y=y, when=T0 + datetime.timedelta(minutes=minute), width=1024,
             height=1024, slices=1, um=0.86, objective="20x", zoom="0.72", average="2", laser={"green": 5.0}, gain={"green": 50})
    return {**m, **kw}


def row(n=5, **kw):
    """n places in a line, named as the microscope does."""
    return {f"Captured {i}" if i else "Captured": scan(2000 * i, minute=i, **kw) for i in range(n)}


def cut(**kw):
    """8 scans around two tube cuts."""
    spots = [(cx + dx, dy) for cx in (0, 20000) for dx, dy in ((4000, 0), (0, 4000), (-4000, 0), (0, -4000))]
    return {f"Captured {i}" if i else "Captured": scan(x, y, minute=i, **kw) for i, (x, y) in enumerate(spots)}


@pytest.fixture
def describe(monkeypatch):
    def go(exp, **kw):
        monkeypatch.setattr(survey, "files", lambda p: exp[os.path.basename(p)])
        return survey.describe({n: n for n in exp}, **kw)
    return go


def experiment():
    return {f"{c}_D{d}_r{r}": row() for c in ("FI", "SH") for d in (3, 6) for r in (1, 2, 3)}


def texts(o, folder):
    return [f["text"] for f in o["findings"][folder]]


def test_names_of_the_tube_experiments_are_read_as_before():
    got, parts = survey.read_names(["A3_P1", "B12_P3", "control"])
    assert got["A3_P1"] == dict(condition="A", sample="3", day="", position="P1")
    assert got["B12_P3"] == dict(condition="B", sample="12", day="", position="P3")
    assert got["control"]["condition"] == "control" and parts == []


def test_names_with_day_and_replicate():
    got, parts = survey.read_names(["D0_r1", "FI_D3_r2"])
    assert got["FI_D3_r2"] == dict(condition="FI", sample="2", day="3", position="")
    assert got["D0_r1"] == dict(condition="", sample="1", day="0", position="")
    assert {p["key"]: p["role"] for p in parts} == {"D": "day", "r": "replicate", "*": "condition"}
    assert {p["key"]: p["values"] for p in parts} == {"D": ["D0", "D3"], "r": ["r1", "r2"], "*": ["FI"]}
    got, _ = survey.read_names(["D0_r1", "FI_D3_r2"], {"D": "condition"})       # corrected by the user
    assert got["FI_D3_r2"]["condition"] == "FI D3" and got["FI_D3_r2"]["day"] == ""


def test_layouts_are_told_apart(describe):
    assert describe(experiment())["layout"] == "spots"
    tubes = {f"A{i}_P1": cut() for i in range(3)}
    assert describe(tubes)["layout"] == "tube"
    del tubes["A1_P1"]["Captured 3"]        # a missing scan doesn't make it another layout
    assert describe(tubes)["layout"] == "tube"
    assert describe(tubes, layout="spots")["layout"] == "spots"


def test_a_normal_experiment_has_no_findings(describe):
    for exp in (experiment(), {f"A{i}_P{p}": cut() for i in range(3) for p in (1, 2)}):
        o = describe(exp)
        assert not any(o["findings"].values())


def test_a_misnamed_and_a_missing_scan(describe):
    exp = experiment()
    f = exp["FI_D3_r3"]
    f["-"] = f.pop("Captured 1")
    del f["Captured"]
    found = describe(exp)["findings"]
    assert [x["rule"] for x in found["FI_D3_r3"]] == ["name", "count"]
    assert "probably Captured 1" in found["FI_D3_r3"][0]["text"] and found["FI_D3_r3"][0]["file"] == "-"
    assert found["FI_D3_r3"][1]["text"] == "4 places scanned, most folders have 5. Captured is missing."
    assert not any(v for k, v in found.items() if k != "FI_D3_r3")


def test_a_retake_is_not_an_extra_place(describe):
    exp = experiment()
    exp["FI_D3_r1"]["Captured 5"] = scan(2000 * 4 + 50, minute=9)
    assert texts(describe(exp), "FI_D3_r1") == []


def test_order_copy_damage_and_missing_folder(describe):
    exp = experiment()
    exp["FI_D3_r1"]["Captured 2"]["when"] = T0 + datetime.timedelta(minutes=30)
    exp["FI_D3_r2"]["Captured 5"] = dict(exp["FI_D3_r2"]["Captured 4"])
    exp["FI_D6_r1"]["Captured 5"] = dict(kind="unreadable", error="x")
    del exp["SH_D6_r3"]
    o = describe(exp)
    assert "Captured 2 was taken after higher-numbered" in texts(o, "FI_D3_r1")[0]
    assert "are the same scan" in texts(o, "FI_D3_r2")[0]
    assert "can't be read" in texts(o, "FI_D6_r1")[0]
    assert "No folder for replicate 3" in texts(o, "SH_D6_r1")[0]


def test_moderate_gain_and_laser_differences_are_expected(describe):
    """They are adjusted while scanning, inside a folder and between days; the groups are shown, not reported."""
    exp = {n: row(gain={"green": 40 if "_D3" in n else 60}) for n in experiment()}
    exp["SH_D3_r2"]["Captured 1"]["gain"] = {"green": 60}
    o = describe(exp)
    assert not any(o["findings"].values())
    assert ["FI day 3", [[40, 15]]] in o["gain_by"]["green"]


def test_gain_far_out_of_range_is_reported(describe):
    exp = experiment()
    exp["SH_D3_r2"]["Captured 1"]["gain"] = {"green": 90}
    o = describe(exp)
    assert texts(o, "SH_D3_r2") == ["Green detector gain 90 for Captured 1, far from the rest of the experiment (typically 50)."]
    assert sum(map(len, o["findings"].values())) == 1


def test_a_decision_lasts_until_what_was_found_changes(describe):
    """The id has the facts, not the wording or what other folders have."""
    exp = experiment()
    del exp["FI_D3_r3"]["Captured 2"]
    one = describe(exp)["findings"]["FI_D3_r3"][0]["id"]
    assert "scanned" not in one
    del exp["FI_D3_r3"]["Captured 3"]
    assert describe(exp)["findings"]["FI_D3_r3"][0]["id"] != one


def test_a_scan_left_out_is_not_looked_at(describe):
    exp = experiment()
    exp["FI_D3_r1"]["test"] = scan(50000, minute=20, um=0.4)
    assert len(texts(describe(exp), "FI_D3_r1")) >= 2
    assert texts(describe(exp, ignore={"FI_D3_r1": ["test"]}), "FI_D3_r1") == []


def test_separate_places_are_not_turned_but_retakes_are_found():
    ori, warnings = core.spots({"a": (0, 0), "b": (5000, 0), "c": (5050, 0)}, {"a": T0, "b": T0, "c": T0 + datetime.timedelta(1)})
    assert {o["rot"] for o in ori.values()} == {0}
    assert ori["b"]["use"] is False and ori["b"]["retake_of"] == "c" and len(warnings) == 1


def test_a_damaged_file_is_reported_and_does_not_stop_the_rest(tmp_path):
    (tmp_path / "Captured.nd2").write_bytes(b"not an nd2 file")
    ori, warnings, n = pipeline.check_layout(str(tmp_path))
    assert (ori, warnings, n) == ({}, ["Captured can't be read"], 0)
    with pytest.raises(ValueError, match="can't be read"):
        pipeline.process_folder(str(tmp_path), str(tmp_path / "out"))


# ---------- in the app

def test_overview_of_the_sample_folder(app):
    o = app.get("/api/overview")["overview"]
    assert o["layout"] == "tube" and o["counts"]["images"] == 8 and o["names"]["A3_P1"]["position"] == "P1"
    assert o["findings"]["A3_P1"] == []


def test_a_damaged_scan_can_be_left_out(app):
    bad = os.path.join(app.scans, "A3_P1", "Captured 9.nd2")
    with open(bad, "wb") as fh:
        fh.write(b"broken")
    assert any("can't be read" in w for w in app.folder()["layout_warnings"])
    f = app.get("/api/overview")["overview"]["findings"]["A3_P1"][0]
    assert f["rule"] == "unreadable" and f["fine"] is False
    o = app.post("/api/setup", ignore=dict(folder="A3_P1", item=f["file"], on=True))["overview"]
    assert o["findings"]["A3_P1"] == [] and o["counts"]["left_out"] == 1
    assert app.folder()["status"] == "done" and app.folder()["layout_warnings"] == []      # as it was processed
    app.post("/api/setup", ignore=dict(folder="A3_P1", item=f["file"], on=False))
    assert app.folder()["status"] != "done" and os.path.exists(bad)


def test_decisions_are_kept_when_the_settings_change(app):
    app.post("/api/setup", fine=dict(folder="A3_P1", item="x", on=True))
    s = app.get("/api/state")
    app.post("/api/settings", min_size=3)
    assert app.get("/api/state")["settings"]["fine"] == s["settings"]["fine"] == {"A3_P1": ["x"]}


def test_several_findings_can_be_marked_at_once(app):
    app.post("/api/setup", fine=[dict(folder="A3_P1", item="x", on=True), dict(folder="", item="y", on=True)])
    assert app.get("/api/state")["settings"]["fine"] == {"A3_P1": ["x"], "": ["y"]}


def test_choosing_another_layout_needs_processing_again(app):
    assert app.folder()["status"] == "done"
    assert app.post("/api/setup", layout="spots")["layout"] == "spots"
    assert app.folder()["status"] != "done"
    app.post("/api/setup", layout="auto")
    assert app.folder()["status"] == "done"


def test_bad_choices_are_refused(app):
    for body in (dict(layout="circle"), dict(names={"D": "color"}), dict(ignore=dict(folder="nope", item="x"))):
        assert app.call("/api/setup", body)[0] == 400


def test_an_image_in_the_wrong_folder_is_found(describe):
    a, b = cut(), {n: {**m, "x": m["x"] + 60000, "when": m["when"] + datetime.timedelta(hours=1)} for n, m in cut().items()}
    a["Captured 9"] = b.pop("Captured 5")
    o = describe({"P1": a, "P2": b})
    got = [f for f in o["findings"]["P1"] if f["rule"] == "folder"]
    assert len(got) == 1 and got[0]["file"] == "Captured 9" and "missing from P2" in got[0]["text"] and "between its images" in got[0]["text"]
    assert not [f for f in o["findings"]["P1"] if f["rule"] == "order"]
    assert not any(f["rule"] == "folder" for v in describe({"P1": cut(), "P2": cut()})["findings"].values() for f in v)


def test_a_stack_not_quite_at_an_image_is_reported(describe):
    v = cut()
    v["ND"] = scan(4000 + 900, 0, kind="stack", slices=60)
    assert any("0.9 mm from the nearest image, so it isn't turned" in t for t in texts(describe({"P1": v}), "P1"))
