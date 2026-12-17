"""Many experiments, moved folders, odd names and two windows: the cases the sample scans don't have."""
import os
import shutil

import pytest

from cellpipe import core, plots, survey
from test_survey import describe, experiment, row, scan  # noqa: F401  (describe is a fixture)


# ---------- names

@pytest.mark.parametrize("names, condition, sample", [
    (["WT1", "WT2", "WT3", "KO1", "KO2", "KO3"], {"WT", "KO"}, {"1", "2", "3"}),
    (["PAO1_1", "PAO1_2", "WT_1", "WT_2"], {"PAO1", "WT"}, {"1", "2"}),
    (["Control_1", "Control_2", "Drug_1", "Drug_2"], {"Control", "Drug"}, {"1", "2"}),
])
def test_condition_and_sample_are_told_apart(names, condition, sample):
    got, _ = survey.read_names(names)
    assert {g["condition"] for g in got.values()} == condition
    assert {g["sample"] for g in got.values()} == sample


def test_d03_is_day_3():
    got, _ = survey.read_names(["FI_D03_r1", "FI_D3_r2", "FI_D10_r1"])
    assert [got[n]["day"] for n in got] == ["3", "3", "10"]


def test_names_sort_as_numbers():
    assert sorted(["D10", "D2", "D1", "2_b", "a²"], key=core.natural_key)[:1] == ["2_b"]
    assert sorted(["D10", "D2", "D1"], key=core.natural_key) == ["D1", "D2", "D10"]


def test_brackets_in_a_folder_name(tmp_path):
    d = tmp_path / "JZ2_021 [repeat]"
    d.mkdir()
    (d / "Captured.nd2").touch()
    assert [os.path.basename(p) for p in core.matching(str(d), "*.nd2")] == ["Captured.nd2"]


# ---------- what the scans are

def test_one_red_image_does_not_make_it_a_red_experiment(monkeypatch):
    exp = experiment()
    next(iter(exp.values()))["Captured 1"] = scan(2000, minute=1, channels=["FITC", "TRITC", "TD"])
    monkeypatch.setattr(survey, "files", lambda p: exp[os.path.basename(p)])
    assert not survey.has_red(list(exp))


def test_a_condition_written_two_ways_is_reported(describe):  # noqa: F811
    exp = experiment()
    exp["fi_D6_r4"] = row()
    assert "alike" in {f["rule"] for v in describe(exp)["findings"].values() for f in v}


def test_an_image_with_several_other_settings_is_one_thing(describe):  # noqa: F811
    exp = experiment()
    exp["FI_D3_r1"]["Captured 2"].update(objective="10x", um=1.7, average="4")
    found = describe(exp)["findings"]["FI_D3_r1"]
    assert [f["rule"] for f in found] == ["settings"]
    assert found[0]["text"] == "Captured 2: objective 10x (not 20x), 1.7 µm per pixel (not 0.86), line averaging 4 (not 2)."


# ---------- folders that move

def test_nothing_is_written_when_the_results_folder_is_gone(app):
    moved = app.out + "_moved"
    os.rename(app.out, moved)
    assert app.get("/api/here")["gone"]
    for path, body in (("/api/process", {"folders": ["A3_P1"]}), ("/api/save", {"folders": ["A3_P1"]}),
                       ("/api/check", {"folder": "A3_P1", "step": "images", "on": True})):
        assert app.call(path, body)[0] == 409, path
    assert not os.path.exists(app.out)
    os.rename(moved, app.out)       # connected again
    assert not app.get("/api/here")["gone"] and app.folder()["saved"] == "saved"


def test_a_window_that_shows_another_experiment_changes_nothing(app):
    mine = app.get("/api/state")["experiment"]
    body = {"folder": "A3_P1", "step": "images", "on": True}
    status, reply = app.call("/api/check", body, **{"X-Experiment": "another"})
    assert status == 409 and reply["moved"] and not app.folder()["checks"]["images"]
    assert app.call("/api/check", body, **{"X-Experiment": mine})[0] == 200


# ---------- past scans

def test_the_results_folder_of_an_experiment_is_remembered(app):
    other = os.path.join(app.dir, "other")
    shutil.copytree(app.scans, other)
    app.post("/api/config", input=other, output=None)
    new = app.get("/api/state")["config"]["output"]
    assert new != app.out       # a free folder, not the one another experiment uses
    app.post("/api/config", input=app.scans, output=None, force=True)
    assert app.get("/api/state")["config"]["output"] == app.out


def test_taking_one_off_the_list_deletes_nothing(app):
    other = os.path.join(app.dir, "other")
    os.makedirs(other)
    app.post("/api/config", input=other, output="")
    assert app.get("/api/recent")["total"] == 1
    assert app.post("/api/recent", input=app.scans, output=app.out, removed=True)["total"] == 0
    assert os.path.isdir(app.out) and os.path.isdir(app.scans)
    assert app.post("/api/recent", input=app.scans, output=app.out, removed=False)["total"] == 1


def test_a_list_of_200_is_enough(app):
    for i in range(6):
        d = os.path.join(app.dir, f"exp{i}")
        os.makedirs(d)
        app.post("/api/config", input=d, output="")
    r = app.get("/api/recent")
    assert r["total"] == 6 and [os.path.basename(x["input"]) for x in r["list"]] == ["exp4", "exp3", "exp2", "exp1"]
    assert len(app.get("/api/recent", all=1)["list"]) == 6


def test_plots_are_drawn_again_when_the_names_are_read_differently(tmp_path):
    was = plots._roles(str(tmp_path))
    (tmp_path / "cellpipe_settings.json").write_text('{"names": {"D": "condition"}}')
    assert plots._roles(str(tmp_path)) != was
