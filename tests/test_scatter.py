"""The plot of each colony's position and size: what a panel stands for."""
import json
import os

import pandas as pd
import pytest

from cellpipe import plots
from test_profile import results_positions


def colonies(tmp_path):
    out = results_positions(tmp_path)
    for name in os.listdir(out):
        d = tmp_path / name / "particles"
        os.makedirs(d)
        for f in ("Captured 1", "Captured 2"):
            for color in ("green", "red"):
                pd.DataFrame({"Area": [10, 20], "X": [100, 900], "Y": [5, 6]}).to_csv(d / f"{f}_{color}.csv", index=False)
        (tmp_path / name / "run_info.json").write_text(json.dumps({"settings": {"layout": "tube"}, "file_names": 2}))
    return out


def draw(out, **p):
    plots.plt.close("all")
    with plots._lock, plots.rc(p):
        return plots.make(out, dict(kind="scatter", **p))


@pytest.mark.parametrize("split,panels,stem", [
    (False, ["A", "B"], "scatter_condition_px"),
    (True, ["A P1", "A P2", "B P1", "B P2"], "scatter_condition_by_position_px"),
    ("sample", ["A1", "A2", "B1", "B2"], "scatter_condition_per_sample_px")])
def test_a_panel_per_condition_position_or_sample(tmp_path, split, panels, stem):
    out = colonies(tmp_path)
    fig, t, _ = draw(out, split=split)
    shown = [ax.get_title(loc="left").split(":")[0] for ax in fig.axes if ax.get_visible()]
    assert shown == panels
    per = 32 // len(panels)            # 8 folders x 2 captures x 2 colonies, split evenly
    assert list(t[t["cells"] == "live"]["n"]) == [per] * len(panels)
    assert plots.file_stem(dict(kind="scatter", split=split)) == stem
    assert [k for _, k in plots.panel_ids(out, dict(kind="scatter", split=split))] == panels
    one, _, _ = draw(out, split=split, by="capture", folder="A1_P1")      # one folder: its captures, whatever was chosen
    assert len([a for a in one.axes if a.get_visible()]) == 2
