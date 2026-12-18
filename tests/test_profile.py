"""The center-to-outer plot: how its lines are put into plots."""
import json
import os

import pandas as pd
import pytest
from matplotlib.colors import to_hex

from cellpipe import plots


def results(tmp_path):
    """Two conditions, A and B, two samples each, with more dead toward the outer side in B."""
    for name in ("A1_P1", "A2_P1", "B1_P1", "B2_P1"):
        d = tmp_path / name
        os.makedirs(d)
        files = ["Captured 1", "Captured 2"]
        pd.DataFrame({"folder": name, "file": files, "use": True, "green_count": 5, "red_count": 2,
                      "live_density_pct": 10.0, "dead_density_pct": 1.0, "dead_fraction_pct": 9.0,
                      "width_px": 1600, "um_per_px": 0.5}).to_csv(d / "summary.csv", index=False)
        dead = 3 if name[0] == "B" else 1
        pd.DataFrame([{"file": f, "use": True, "band": b, "x0_px": 100 * b, "x1_px": 100 * b + 100, "band_px": 1000,
                       "live_px": 100 + 10 * b, "dead_px": dead * (b + 1)} for f in files for b in range(16)]
                     ).to_csv(d / "area_profile.csv", index=False)
        (d / "run_info.json").write_text(json.dumps({"settings": {"layout": "tube"}}))
    return str(tmp_path)


def draw(out, **p):
    plots.plt.close("all")
    with plots._lock, plots.rc(p):
        return plots.make(out, dict(kind="profile", **p), fig_settings={"colors": {"B": {"dead": "#112233"}}})


def lines(ax):
    """{legend label: (color, line style, marker)} of the drawn lines."""
    h, lab = ax.get_legend_handles_labels()
    return {lb: (to_hex(x.get_color()), x.get_linestyle(), x.get_marker()) for x, lb in zip(h, lab)}


@pytest.mark.parametrize("group", ["channel", "condition", "all"])
def test_lines_are_grouped_into_plots_with_the_same_colors(tmp_path, group):
    out = results(tmp_path)
    fig, t, info = draw(out, group=group)
    c = {k: {ch: v.lower() for ch, v in x.items()} for k, x in info["colors"].items()}
    assert c["B"]["dead"] == "#112233" and c["A"]["live"] != c["A"]["dead"]
    got = [lines(ax) for ax in fig.axes]
    if group == "channel":       # as before: live in one plot, dead in another, all solid
        assert got == [{"A (n=2)": (c["A"]["live"], "-", "o"), "B (n=2)": (c["B"]["live"], "-", "o")},
                       {"A (n=2)": (c["A"]["dead"], "-", "o"), "B (n=2)": (c["B"]["dead"], "-", "o")}]
    elif group == "condition":   # one per condition, dead dashed with triangles, the y axis shared
        assert [ax.get_title(loc="left") for ax in fig.axes if ax.get_visible()] == ["A", "B"]
        assert got == [{"Live (n=2)": (c["A"]["live"], "-", "o"), "Dead (n=2)": (c["A"]["dead"], "--", "^")},
                       {"Live (n=2)": (c["B"]["live"], "-", "o"), "Dead (n=2)": (c["B"]["dead"], "--", "^")}]
        assert fig.axes[0].get_shared_y_axes().joined(fig.axes[0], fig.axes[1])
        assert fig.axes[0].get_ylim() == fig.axes[1].get_ylim()
    else:
        assert got == [{"A live (n=2)": (c["A"]["live"], "-", "o"), "A dead (n=2)": (c["A"]["dead"], "--", "^"),
                        "B live (n=2)": (c["B"]["live"], "-", "o"), "B dead (n=2)": (c["B"]["dead"], "--", "^")}]
    first, _, _ = draw(out)
    assert all(a.get_xlim() == fig.axes[0].get_xlim() for a in first.axes + fig.axes)
    assert t.equals(draw(out)[1])        # the same numbers in every grouping


def test_grouping_names_the_files_and_the_panels(tmp_path):
    out = results(tmp_path)
    stems = [plots.file_stem(dict(kind="profile", group=g)) for g in ("channel", "condition", "all")]
    assert stems == ["profile_8_bands_um_by_sample", "profile_8_bands_um_by_sample_per_condition",
                     "profile_8_bands_um_by_sample_all_in_one"]
    assert [k for _, k in plots.panel_ids(out, dict(kind="profile", group="condition"))] == ["A", "B"]
    assert plots.panel_ids(out, dict(kind="profile", group="all")) == []
    saved = plots.save(out, dict(kind="profile", group="condition"), name="Profile", formats=(".png", ".svg"), panels=True)
    assert sorted(saved) == sorted(f"plots/Profile{x}" for x in (".png", ".svg", ".csv", " - A.png", " - A.svg", " - B.png", " - B.svg"))


def results_positions(tmp_path):
    """A and B, two samples each, at positions P1 and P2."""
    names = [f"{c}{s}_P{p}" for c in "AB" for s in (1, 2) for p in (1, 2)]
    out = results(tmp_path)
    for name in names:
        if not (tmp_path / name).exists():
            os.makedirs(tmp_path / name)
            for f in ("summary.csv", "area_profile.csv", "run_info.json"):
                (tmp_path / name / f).write_text((tmp_path / (name[:2] + "_P1") / f).read_text().replace(name[:2] + "_P1", name))
    return out


@pytest.mark.parametrize("split,names", [
    (False, ["A (n=2)", "B (n=2)"]),
    (True, ["A P1 (n=2)", "A P2 (n=2)", "B P1 (n=2)", "B P2 (n=2)"]),
    ("sample", ["A1 (n=2)", "A2 (n=2)", "B1 (n=2)", "B2 (n=2)"])])
def test_lines_for_condition_position_or_sample(tmp_path, split, names):
    out = results_positions(tmp_path)
    fig, t, info = draw(out, split=split)
    got = [lines(ax) for ax in fig.axes]
    assert [list(g) for g in got] == [names, names]
    live = {k: v[0] for k, v in got[0].items()}
    if split:
        assert live[names[0]] == live[names[1]] == info["colors"]["A"]["live"].lower()    # a condition's groups keep its color
        assert got[0][names[0]][1:] != got[0][names[1]][1:]                     # and differ by line and marker
        assert ("sample" if split == "sample" else "position") in t.columns
    stem = plots.file_stem(dict(kind="profile", split=split, group="condition"))
    assert stem == {False: "profile_8_bands_um_by_sample_per_condition", True: "profile_8_bands_um_by_position_per_group",
                    "sample": "profile_8_bands_um_per_sample_per_group"}[split]
    fig, _, _ = draw(out, split=split, group="condition")          # one plot per group
    assert [ax.get_title(loc="left") for ax in fig.axes if ax.get_visible()] == [n.split(" (")[0] for n in names]
    keys = [k for _, k in plots.panel_ids(out, dict(kind="profile", split=split, group="condition"))]
    assert len(keys) == len(names)


def test_the_look_of_the_lines_and_the_note_follow_the_choices(tmp_path):
    out = results(tmp_path)
    fig, t, _ = draw(out, group="condition")
    note = fig.texts[-1].get_text().replace("\n", " ")
    assert "Solid line with dots: live; dashed line with triangles: dead." in note and "band: SD." in note
    fig, t, _ = draw(out, group="condition", ls_live=":", mk_live="s", ls_dead="-", mk_dead="none", lw="thick",
                     spread="bars", err="sem", legend="off")
    ax = fig.axes[0]
    assert ax.get_legend() is None
    assert [(x.get_linestyle(), x.get_linewidth()) for x in ax.get_lines() if not x.get_label().startswith("_")] == [(":", 3.5), ("-", 3.5)]
    note = fig.texts[-1].get_text().replace("\n", " ")
    assert "Dotted line with squares: live; solid line: dead." in note and "error bars: SEM." in note
    assert "sem" in t.columns
    assert not ax.collections or all(c.__class__.__name__ != "FillBetweenPolyCollection" for c in ax.collections)


def test_days_of_one_condition_in_one_plot_differ_by_marker(tmp_path):
    """Days of a condition share its colors: with all in one plot their markers tell them apart, and the note says so."""
    out = results(tmp_path)
    for old, new in (("A1_P1", "A_D3_r1"), ("A2_P1", "A_D3_r2"), ("B1_P1", "A_D10_r1"), ("B2_P1", "A_D10_r2")):
        os.rename(tmp_path / old, tmp_path / new)
        for f in ("summary.csv",):
            p = tmp_path / new / f
            p.write_text(p.read_text().replace(old, new))
    fig, _, _ = draw(out, group="all")
    got = lines(fig.axes[0])
    assert len(got) == 4 and len(set(got.values())) == 4
    note = fig.texts[-1].get_text().replace("\n", " ")
    assert "Solid line: live; dashed line: dead." in note
    fig, _, _ = draw(out)            # live/dead as before: the days differ by line style
    assert len(set(lines(fig.axes[0]).values())) == 2


def test_sem_is_sd_over_root_n_and_odd_choices_are_ignored(tmp_path):
    out = results(tmp_path)
    t = draw(out, err="sem")[1]
    assert (t["sem"] - t["sd"] / 2 ** 0.5).abs().max() < 1e-3
    fig, t, _ = draw(out, group=["all"], split={"x": 1}, ls_live=["-"], lw=[1], ms={}, spread=5, err=None, legend=[])
    base = draw(out)[1]
    assert t.equals(base) and len(fig.axes) == 2
    assert plots.file_stem(dict(kind="profile", group=["all"])) == "profile_8_bands_um_by_sample"


@pytest.mark.parametrize("n,w,shape", [(2, 4, (1, 2)), (4, 4, (1, 4)), (4, 4.6, (1, 4)), (3, 6.7, (1, 3)), (6, 4, (2, 3)),
                                       (8, 4, (2, 4)), (12, 4, (4, 3)), (7, 4, (2, 4)), (5, 6.7, (3, 2)), (6, 6.7, (3, 2)), (6, 4.6, (2, 3)), (8, 4.6, (2, 4)), (6, 5.5, (2, 3)),
                                       (3, 10, (3, 1))])
def test_many_panels_wrap_into_rows(n, w, shape):
    """Never one long row: up to 4 stay in one row as before (one a row when a panel is wider than 9 in); past 4, 3 or 4 a
    row, fewest empty places, 2 a row for wide panels; the empty places of the last row are hidden."""
    from cellpipe import plots
    fig, axes = plots._grid(n, w)
    assert axes.shape == shape
    assert sum(ax.get_visible() for ax in axes.flat) == n
    plots.plt.close(fig)


def test_the_shared_y_axis_holds_every_plot(tmp_path):
    """One plot per condition on the same y axis: B's higher dead line fits, not only A's."""
    out = results(tmp_path)
    for name in ("B1_P1", "B2_P1"):           # B's live lines twice as high as A's
        f = os.path.join(out, name, "area_profile.csv")
        d = pd.read_csv(f)
        d["live_px"] *= 2
        d.to_csv(f, index=False)
    fig, t, info = draw(out, group="condition")
    top = max(max(ln.get_ydata()) for ax in fig.axes for ln in ax.get_lines() if len(ln.get_ydata()))
    assert all(ax.get_ylim()[1] >= top for ax in fig.axes if ax.get_visible())


@pytest.mark.parametrize("cols,shape", [(2, (3, 2)), (6, (1, 6)), (9, (1, 6)), ("x", (2, 3)), (0, (2, 3))])
def test_plots_per_row_as_chosen(cols, shape):
    """Per row: the number chosen (no more than there are plots); anything else is the automatic rows."""
    plots.CTX["p"] = {"cols": cols}
    try:
        fig, axes = plots._grid(6, 4)
    finally:
        plots.CTX["p"] = {}
    assert axes.shape == shape
    plots.plt.close(fig)


def test_six_plots_in_two_rows_each_have_their_labels_and_legend(tmp_path):
    """One plot per position in two rows: every plot has its x label, y numbers and legend; side legends widen the figure
    once per column, not once per plot."""
    out = results(tmp_path)
    for name in ("A1_P2", "A2_P2", "B1_P2", "B2_P2"):
        import shutil
        shutil.copytree(os.path.join(out, name[:4] + "1"), os.path.join(out, name))
    fig, t, info = draw(out, group="condition", split=True)
    shown = [ax for ax in fig.axes if ax.get_visible()]
    assert len(shown) == 4 and fig.axes[0].get_gridspec().ncols == 4          # four: still one row
    fig, t, info = draw(out, group="condition", split=True, cols=2)
    shown = [ax for ax in fig.axes if ax.get_visible()]
    assert len(shown) == 4 and fig.axes[0].get_gridspec().nrows == 2
    assert all(ax.get_xlabel() and ax.get_legend() is not None for ax in shown)
    assert all(lb.get_text() for ax in shown for lb in ax.get_yticklabels()[:1])
    wide = draw(out, group="condition", split=True, cols=2, legend="side")[0].get_figwidth()
    narrow = draw(out, group="condition", split=True, cols=2, legend="inside")[0].get_figwidth()
    assert narrow < wide < narrow + 2 * 3          # two columns' legends at most
