"""The plot over days: one line per condition, samples as separate dots, a shared start."""
import json
import os

import pandas as pd
import pytest
from scipy.stats import ttest_ind

from cellpipe import plots


def results(tmp_path, values, red=False):
    """Finished folders with these stained areas: {folder name: [one value per capture]}."""
    for name, vs in values.items():
        d = tmp_path / name
        os.makedirs(d)
        s = pd.DataFrame({"folder": name, "file": [f"Captured {i}" for i in range(len(vs))], "use": True, "green_count": 5,
                          "width_px": 1024, "um_per_px": 1.0})
        if red:
            s["red_count"], s["live_density_pct"], s["dead_density_pct"], s["dead_fraction_pct"] = 2, vs, 1.0, 10.0
        else:
            s["stained_density_pct"] = vs
        s.to_csv(d / "summary.csv", index=False)
        (d / "area_profile.csv").write_text("")
        (d / "run_info.json").write_text(json.dumps({"settings": {"layout": "spots"}}))
    return str(tmp_path)


DATA = {"D0_r1": [1, 3], "D0_r2": [4], "FI_D3_r1": [10], "FI_D3_r2": [20], "FI_D10_r1": [30], "FI_D10_r2": [50],
        "SH_D3_r1": [5], "SH_D3_r2": [7], "SH_D10_r1": [8], "SH_D10_r2": [9]}


def draw(out, fig=None, **p):
    """(figure, table, info); the figure is closed by the next one."""
    plots.plt.close("all")
    with plots._lock, plots.rc(p):
        return plots.make(out, dict(kind="days", **p), fig_settings=fig)


def lines(fig):
    """The drawn lines that join days: [(x values, y values)]"""
    return [(list(ln.get_xdata()), list(ln.get_ydata())) for ln in fig.axes[0].lines if len(ln.get_xdata()) == 3]


def test_means_per_day_with_day_0_as_the_start_of_both(tmp_path):
    fig, t, _ = draw(results(tmp_path, DATA))
    got = {(r.condition, r.day): (r.n, r.mean) for r in t.itertuples()}
    assert got == {("shared start", "0"): (2, 3), ("FI", "3"): (2, 15), ("FI", "10"): (2, 40), ("SH", "3"): (2, 6),
                   ("SH", "10"): (2, 8.5)}
    assert sorted(y for _, y in lines(fig)) == [[3, 6, 8.5], [3, 15, 40]]


def test_days_are_to_scale_and_in_order(tmp_path):
    fig, _, _ = draw(results(tmp_path, DATA))
    assert list(fig.axes[0].get_xticks()) == [0, 3, 10]
    for x, _ in lines(fig):
        assert x[0] == 0 and x[1] == pytest.approx(3, abs=0.4) and x[2] == pytest.approx(10, abs=0.4)


def test_samples_are_dots_and_open_their_folder(tmp_path):
    _, _, info = draw(results(tmp_path, DATA))
    dots = [m for m in info["marks"] if m["kind"] == "dot"]
    assert sorted(m["open"] for m in dots) == sorted(DATA)
    assert any(m["tip"].startswith("FI, day 3, sample 1\n") for m in dots)


def test_one_day_is_not_enough(tmp_path):
    with pytest.raises(ValueError, match="at least two days"):
        draw(results(tmp_path, {k: v for k, v in DATA.items() if "D3" in k}))


def test_a_condition_with_its_own_day_0_does_not_use_the_shared_one(tmp_path):
    fig, t, _ = draw(results(tmp_path, {"D0_r1": [1], "FI_D0_r1": [2], "FI_D3_r1": [10], "SH_D3_r1": [5]}))
    joined = sorted(list(ln.get_ydata()) for ln in fig.axes[0].lines if ln.get_label() in ("FI", "SH"))
    assert joined == [[1, 5], [2, 10]]


def test_days_without_any_condition_are_one_line(tmp_path):
    fig, t, _ = draw(results(tmp_path, {"D0_r1": [1], "D3_r1": [2], "D6_r1": [4]}))
    assert lines(fig)[0] == ([0, 3, 6], [1, 2, 4]) and set(t["condition"]) == {"none"}


def test_renamed_colored_and_left_out(tmp_path):
    out = results(tmp_path, DATA)
    _, t, info = draw(out, {"labels": {"FI": "Filtered"}, "colors": {"FI": {"live": "#123abc"}}, "hide": ["FI_D3_r2"]})
    assert "Filtered" in set(t["condition"]) and info["colors"]["FI"]["live"] == "#123abc"
    assert t.set_index(["condition", "day"]).loc[("Filtered", "3"), "n"] == 1


def test_red_and_green_scans_get_live_and_dead(tmp_path):
    fig, t, _ = draw(results(tmp_path, DATA, red=True))
    assert len(fig.axes) == 3 and t["measure"].nunique() == 3


def test_saved_with_its_numbers(tmp_path):
    out = results(tmp_path, DATA)
    files = plots.save(out, dict(kind="days", measures="area"), name="Over the days", formats=[".png"])
    assert files == ["plots/Over the days.png", "plots/Over the days.csv"]
    assert len(pd.read_csv(os.path.join(out, files[1]))) == 5


def p_of(t):
    return {d: p for d, p in zip(t["day"], t["p_between_conditions"]) if p == p and p is not None}


@pytest.mark.parametrize("style", ["lines", "bars"])
def test_p_values_are_welch_t_tests_per_day(tmp_path, style):
    fig, t, _ = draw(results(tmp_path, DATA), dstyle=style)
    assert p_of(t) == {d: pytest.approx(ttest_ind(a, b, equal_var=False).pvalue, abs=1e-4)
                       for d, a, b in (("3", [10, 20], [5, 7]), ("10", [30, 50], [8, 9]))}
    ax = fig.axes[0]
    shown = [a for a in ax.texts if a.get_text().startswith("p = ")]
    top = ax.get_window_extent().y1
    assert len(shown) == 2 and all(a.get_window_extent().y1 <= top for a in shown)      # inside the box


def test_p_values_can_be_hidden_and_need_two_conditions_with_two_samples(tmp_path):
    _, t, _ = draw(results(tmp_path / "a", DATA), pvalues=False)
    assert "p_between_conditions" not in t
    _, t, _ = draw(results(tmp_path / "b", {**DATA, "XX_D3_r1": [1], "XX_D3_r2": [2]}))
    assert "p_between_conditions" not in t
    _, t, _ = draw(results(tmp_path / "c", {k: v for k, v in DATA.items() if k != "SH_D3_r2"}))
    assert list(p_of(t)) == ["10"]


def test_the_note_says_n_and_why_a_p_value_is_missing(tmp_path):
    fig, _, _ = draw(results(tmp_path, {k: v for k, v in DATA.items() if k != "SH_D3_r2"}))
    note = " ".join(" ".join(t.get_text().split()) for t in fig.texts)
    assert "n = 2 samples per group and day (1 for SH day 3)." in note and "No p-value for day 3:" in note


def test_groups_start_with_day_0_and_a_condition_keeps_its_color(tmp_path):
    plots.plt.close("all")
    with plots._lock, plots.rc({}):
        _, t, _ = plots.make(results(tmp_path, DATA), dict(kind="compare"))
        assert list(t["group"]) == ["day 0", "FI day 3", "FI day 10", "SH day 3", "SH day 10"]
        colors = [plots.cond_color(c, "live") for c in t["group"]]
    assert colors[0] == plots.SHARED and colors[1] == colors[2] != colors[3] == colors[4]


def test_bars_have_the_same_numbers_as_lines(tmp_path):
    out = results(tmp_path, DATA)
    bars, lines_ = draw(out, dstyle="bars")[1:], draw(out)[1]
    assert bars[0].equals(lines_) and sum(m["kind"] == "bar" for m in bars[1]["marks"]) == 5


def test_a_sample_can_be_the_median_of_its_images(tmp_path):
    out = results(tmp_path, {"D0_r1": [1, 1, 10], "FI_D3_r1": [2, 3, 40]})
    assert list(draw(out)[1]["mean"]) == [4, 15] and list(draw(out, value="median")[1]["mean"]) == [1, 3]


@pytest.mark.parametrize("y", [dict(ymode="log"), dict(ymode="fit"), dict(ymode="fixed", ymin=0, ymax=20)], ids=lambda y: y["ymode"])
def test_p_values_with_other_axes(tmp_path, y):
    fig, _, _ = draw(results(tmp_path, DATA), dstyle="bars", **y)
    if y["ymode"] == "fixed":
        assert fig.axes[0].get_ylim() == (0, 20)


@pytest.mark.parametrize("style", ["lines", "bars"])
def test_the_smallest_text_in_a_narrow_plot_can_be_drawn(tmp_path, style):
    """Helvetica of the Mac fails below 5.6 pt ("failed to load glyph")."""
    svg, _, _ = plots.render(results(tmp_path, DATA), dict(kind="days", dstyle=style, font=6, w=2))
    assert "<svg" in svg


def test_typing_only_the_lower_end_of_the_y_axis(tmp_path):
    fig, _, _ = draw(results(tmp_path, DATA), ymode="fixed", ymin=5)
    lo, hi = fig.axes[0].get_ylim()
    assert lo == 5 and hi > 40


def test_line_width_sem_and_no_legend_as_chosen(tmp_path):
    out = results(tmp_path, DATA)
    fig, t, _ = draw(out, lw="thin", err="sem", legend="off")
    assert {ln.get_linewidth() for ln in fig.axes[0].lines if len(ln.get_xdata()) == 3} == {1.5}
    assert fig.axes[0].get_legend() is None
    assert "Error bars: SEM of the samples." in fig.texts[-1].get_text().replace("\n", " ")
    r = t[(t["condition"] == "FI") & (t["day"] == "3")].iloc[0]
    assert r["sem"] == pytest.approx(r["sd"] / 2 ** 0.5, abs=1e-3)
