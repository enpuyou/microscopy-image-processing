"""Plots from finished results folders (the app's step 6).

Every plot comes with the table of numbers it shows, and can be saved to <results>/plots/
as PNG (500 dpi), SVG and CSV.

Style follows the lab's research_publication.mplstyle: a full black box, no grid, black outward
ticks on the left and bottom, bars with a black outline, black capped error bars.

Plots:
    compare   conditions side by side (e.g. all A against all B), one panel per measure.
              Dots are replicates (samples, or folders), with mean and SD.
    profile   cells per capture across the image, from the tube center (left) to the outer
              layer (right), one line per condition.
    scatter   each colony's horizontal position against its area.
"""
import glob
import io
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

# Lab colours: live green and dead red from the old notebooks, where live and dead are shown
# together; one colour per condition (A pink, B teal, from the lab's condition guide), in the
# order the conditions sort, where conditions are compared.
# Olive for live, rose for dead; dark for the first condition, light for the second (the lab's
# palette), then an in-between and a lighter step for a third and fourth condition.
LIVE_SHADES = ["#545A1F", "#BCC282", "#888E50", "#DFE2C0"]
DEAD_SHADES = ["#A83A55", "#ECB0BC", "#CA7588", "#F6D8DE"]
LIVE, DEAD = LIVE_SHADES[0], DEAD_SHADES[0]
CONDITION_COLORS = LIVE_SHADES
INK, SOFT = "#000000", "#555555"
FRAME = 2.0          # box and tick width (pt)
ERR = 1.5            # error bars, thinner than the box
PANEL = (4.6, 4.8)   # inches per panel: a little taller than wide
LINESTYLES = ["-", "--", ":", "-."]


def _note(fig, text, y):
    """A grey note under the figure, wrapped to the figure's width so it never widens the image."""
    import textwrap
    width = max(40, int(fig.get_figwidth() * 13))
    lines = textwrap.wrap(text, width)
    fig.text(0, y - 0.045 * (len(lines) - 1), "\n".join(lines), fontsize=10, color=SOFT,
             transform=fig.transFigure, va="top")


def cond_color(i, chan="live"):
    """Condition i's colour for live (teal) or dead (rose); past four the colours repeat."""
    shades = DEAD_SHADES if chan == "dead" else LIVE_SHADES
    return shades[i % len(shades)]


def chan_of(measure):
    return "dead" if measure in ("dead_density_pct", "dead_fraction_pct", "red_count") else "live"

# Live/dead by area (pixel labels from the raw thresholds): red = dead, green without red = live.
MEASURES = {
    "live_density_pct": ("Live area, % of image", LIVE, "o"),
    "dead_density_pct": ("Dead area, % of image", DEAD, "^"),
    "dead_fraction_pct": ("Dead, % of stained area", DEAD, "^"),
    "green_count": ("Green colonies per capture", LIVE, "o"),
    "red_count": ("Red colonies per capture", DEAD, "^"),
}
SETS = {"area": ["live_density_pct", "dead_density_pct", "dead_fraction_pct"], "cells": ["green_count", "red_count"]}

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Helvetica", "Arial", "DejaVu Sans"],
    "font.size": 14, "axes.labelsize": 14, "axes.titlesize": 14, "axes.titleweight": "normal",
    "xtick.labelsize": 12, "ytick.labelsize": 12, "legend.fontsize": 11, "legend.frameon": False,
    "axes.facecolor": "white", "figure.facecolor": "white", "savefig.facecolor": "white",
    "axes.edgecolor": INK, "axes.linewidth": FRAME, "axes.grid": False, "axes.labelcolor": INK,
    "axes.spines.top": True, "axes.spines.right": True, "axes.spines.left": True, "axes.spines.bottom": True,
    "xtick.color": INK, "ytick.color": INK, "xtick.direction": "out", "ytick.direction": "out",
    "xtick.major.width": FRAME, "ytick.major.width": FRAME, "xtick.major.size": 6, "ytick.major.size": 6,
    "xtick.minor.width": 1.2, "ytick.minor.width": 1.2, "xtick.minor.size": 3, "ytick.minor.size": 3,
    "xtick.top": False, "ytick.right": False,
    "lines.linewidth": 2.5, "lines.markersize": 7, "svg.fonttype": "none",
    "figure.dpi": 100, "savefig.bbox": "tight", "savefig.dpi": 500,
})


def parse_name(name):
    head, _, pos = name.partition("_")
    cond = "".join(c for c in head if c.isalpha()) or head
    return cond, head[len(cond):], pos


def load(out_root, only=None):
    """Used captures of every finished folder (or only the named ones), with condition, sample
    and position columns. Returns (rows, finished folder names)."""
    parts, done = [], []
    for ri in sorted(glob.glob(os.path.join(out_root, "*", "run_info.json"))):
        d = os.path.dirname(ri)
        if only is not None and os.path.basename(d) not in only:
            continue
        sp = os.path.join(d, "summary.csv")
        if not os.path.exists(sp) or not os.path.exists(os.path.join(d, "area_profile.csv")):
            continue  # not processed yet, or processed before live/dead by area
        s = pd.read_csv(sp)
        s = s[s["use"]].copy()
        name = os.path.basename(d)
        s["condition"], s["sample"], s["position"] = parse_name(name)
        parts.append(s)
        done.append(name)
    return (pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()), done


def replicates(rows, measures, unit, split):
    """Mean per replicate. unit 'sample': a sample's captures from all its positions together
    (or per position when split by position); unit 'folder': one value per scan folder.
    split 'sample' (one bar per sample): one value per scan folder, i.e. per position."""
    by_pos = split is True or split == "sample" or unit == "folder"
    keys = ["condition", "sample"] + (["position"] if by_pos else [])
    r = rows.groupby(keys, as_index=False)[measures].mean()
    r["replicate"] = r["condition"] + r["sample"] + (("_" + r["position"]) if "position" in r else "")
    return r


def _num(v):
    try:
        return (0, int(v))
    except (TypeError, ValueError):
        return (1, str(v))


def _groups(rep, split):
    """Bars along the x axis: per condition, per condition and position, or per sample."""
    if split == "sample":
        g = sorted({(c, sm) for c, sm in zip(rep["condition"], rep["sample"])}, key=lambda k: (k[0], _num(k[1])))
        return g, [f"{c}{sm}" for c, sm in g], lambda df, k: df[(df["condition"] == k[0]) & (df["sample"] == k[1])]
    if split:
        g = sorted({(c, p) for c, p in zip(rep["condition"], rep["position"])})
        return g, [f"{c}\n{p}" for c, p in g], lambda df, k: df[(df["condition"] == k[0]) & (df["position"] == k[1])]
    g = sorted(rep["condition"].unique())
    return g, list(g), lambda df, k: df[df["condition"] == k]


def _x(groups, split):
    x = np.arange(len(groups), dtype=float)
    if split:  # a gap between conditions
        cond = [k[0] for k in groups]
        x = x + np.cumsum([0] + [0.6 if cond[i] != cond[i - 1] else 0 for i in range(1, len(cond))])
    return x


def _stats(v):
    return (v.mean(), v.std(ddof=1) if len(v) > 1 else 0.0) if len(v) else (np.nan, np.nan)


def _what(unit, split):
    if split == "sample":
        return "scan folder (one position of the sample)", "positions"
    return ("sample (its captures averaged)", "samples") if unit == "sample" else ("scan folder", "scan folders")


def compare(rows, measures="area", unit="sample", split=False, style="dots", panels=None):
    """Conditions side by side. style 'dots' or 'bars': one panel per measure, coloured by
    condition. style 'paired': one panel, live and dead bars next to each other per group."""
    if style == "paired":
        return paired(rows, measures, unit, split)
    ms = [m for m in SETS[measures] if panels is None or m in panels]
    rep = replicates(rows, ms, unit, split)
    groups, labels, pick = _groups(rep, split)
    x = _x(groups, split)
    conds = sorted(rep["condition"].unique())
    w = max(PANEL[0], 0.55 * len(groups) + 1.8)
    fig, axes = plt.subplots(1, len(ms), figsize=(w * len(ms), PANEL[1]), squeeze=False)
    table = []
    rng = np.random.default_rng(0)
    for ax, m in zip(axes[0], ms):
        title, _, _ = MEASURES[m]
        for xi, k in zip(x, groups):
            color = cond_color(conds.index(k if isinstance(k, str) else k[0]), chan_of(m))
            v = pick(rep, k)[m].dropna().to_numpy()
            mean, sd = _stats(v)
            if style == "bars":
                ax.bar(xi, mean, width=0.6, color=color, edgecolor=INK, linewidth=1.5, zorder=1)
            else:
                ax.plot([xi - 0.24, xi + 0.24], [mean, mean], color=INK, lw=2.5, solid_capstyle="butt", zorder=3)
            ax.errorbar(xi, mean, yerr=sd, color=INK, capsize=7, elinewidth=ERR, capthick=ERR, zorder=3,
                        fmt="none")
            jit = rng.uniform(-0.13, 0.13, len(v))
            ax.scatter(xi + jit, v, s=42, marker="o", color="white" if style == "bars" else color,
                       edgecolor=INK, linewidth=1, zorder=4)
            table.append({"measure": title, "group": k if isinstance(k, str) else "".join(k) if split == "sample"
                          else " ".join(k), "n": len(v), "mean": round(mean, 3), "sd": round(sd, 3),
                          "values": ", ".join(f"{a:.3g}" for a in v)})
        ax.set_ylabel(title)
        ax.set_xticks(x, labels)
        ax.set_xlabel("Sample" if split == "sample" else "Condition")
        ax.set_ylim(bottom=0)
        ax.set_xlim(x[0] - 0.6, x[-1] + 0.6)
    one, many = _what(unit, split)
    note = (f"Each dot is one {one}. {'Bar' if style == 'bars' else 'Line'}: mean; error bars: SD between {many}. "
            f"n per {'bar' if style == 'bars' else 'group'} is in the table.")
    _note(fig, note, -0.06)
    fig.tight_layout()
    return fig, pd.DataFrame(table)


def paired(rows, measures="area", unit="sample", split=False):
    """Live and dead bars next to each other for each group (as the lab's older bar plots), with
    replicate dots and capped SD error bars."""
    live, dead = SETS[measures][:2]          # live/dead area, or green/red colonies
    rep = replicates(rows, [live, dead], unit, split)
    groups, labels, pick = _groups(rep, split)
    x = _x(groups, split)
    bw = 0.38
    fig, ax = plt.subplots(figsize=(max(PANEL[0], 0.8 * len(groups) + 1.8), PANEL[1]))
    rng = np.random.default_rng(0)
    table = []
    names = {"area": ("live", "dead"), "cells": ("green", "red")}[measures]
    conds = sorted(rep["condition"].unique())
    seen = set()
    for j, (m, chan, name) in enumerate(((live, "live", names[0]), (dead, "dead", names[1]))):
        off = (j - 0.5) * bw
        for xi, k in zip(x, groups):
            c = k if isinstance(k, str) else k[0]
            v = pick(rep, k)[m].dropna().to_numpy()
            mean, sd = _stats(v)
            lab = f"{c} {name}"
            ax.bar(xi + off, mean, width=bw, color=cond_color(conds.index(c), chan), edgecolor=INK, linewidth=1.5,
                   zorder=1, label=None if lab in seen else lab)
            seen.add(lab)
            ax.errorbar(xi + off, mean, yerr=sd, color=INK, capsize=5, elinewidth=ERR, capthick=ERR, zorder=3,
                        fmt="none")
            ax.scatter(xi + off + rng.uniform(-0.08, 0.08, len(v)), v, s=30, color="white", edgecolor=INK,
                       linewidth=1, zorder=4)
            table.append({"measure": MEASURES[m][0], "group": k if isinstance(k, str) else "".join(k)
                          if split == "sample" else " ".join(k), "n": len(v), "mean": round(mean, 3),
                          "sd": round(sd, 3), "values": ", ".join(f"{a:.3g}" for a in v)})
    ax.set_xticks(x, labels)
    ax.set_xlabel("Sample" if split == "sample" else "Condition")
    ax.set_ylabel("Area, % of image" if measures == "area" else "Colonies per capture")
    ax.set_ylim(bottom=0)
    ax.set_xlim(x[0] - 0.6, x[-1] + 0.6)
    h, lab = ax.get_legend_handles_labels()
    order = sorted(range(len(lab)), key=lambda i: (lab[i].split()[0], lab[i].split()[1] != names[0]))
    ax.legend([h[i] for i in order], [lab[i] for i in order], loc="lower left", bbox_to_anchor=(0, 1.01),
              ncol=min(4, len(lab)), borderaxespad=0, handlelength=1.2, columnspacing=1.2)
    one, many = _what(unit, split)
    _note(fig, f"Each dot is one {one}. Bar: mean; error bars: SD between {many}. n per bar is in the table.", -0.06)
    fig.tight_layout()
    return fig, pd.DataFrame(table)


def _particles(out_root, rows):
    """All cells from the used captures: folder, file, condition, channel, X, Area, width, um_per_px."""
    parts = []
    for r in rows.itertuples():
        for ch, chan in (("C1", "live"), ("C2", "dead")):
            p = os.path.join(out_root, r.folder, "particles", f"{r.file}_{ch}.csv")
            if os.path.exists(p):
                d = pd.read_csv(p, usecols=["Area", "X", "Y"])
                d["folder"], d["file"], d["condition"], d["sample"] = r.folder, r.file, r.condition, r.sample
                d["position"], d["channel"], d["width"], d["um"] = r.position, chan, r.width_px, r.um_per_px
                parts.append(d)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def profile(out_root, rows, bands=8, units="um", unit="sample", panels=None):
    """Live and dead area in vertical bands, from the tube-center side (left) to the outer side,
    as % of each band's pixels. Built from area_profile.csv (16 bands per capture)."""
    parts = []
    for r in rows[["condition", "sample", "position", "folder", "file"]].itertuples(index=False):
        p = os.path.join(out_root, r.folder, "area_profile.csv")
        d = pd.read_csv(p)
        d = d[d["file"] == r.file].copy()
        for k in ("condition", "sample", "position", "folder"):
            d[k] = getattr(r, k)
        parts.append(d)
    if not parts:
        raise ValueError("No captures found in the finished folders.")
    b16 = pd.concat(parts, ignore_index=True)
    fine = int(b16["band"].max()) + 1
    b16["band"] = b16["band"] * bands // fine
    per_cap = b16.groupby(["condition", "sample", "position", "folder", "file", "band"], as_index=False)[
        ["band_px", "live_px", "dead_px"]].sum()
    per_cap["live"] = 100 * per_cap["live_px"] / per_cap["band_px"]
    per_cap["dead"] = 100 * per_cap["dead_px"] / per_cap["band_px"]
    keys = ["condition", "sample"] + (["position"] if unit == "folder" else [])
    rep = per_cap.groupby(keys + ["band"], as_index=False)[["live", "dead"]].mean()
    width = float(rows["width_px"].median())
    scale = float(rows["um_per_px"].median()) if units == "um" else 1.0
    centers = (np.arange(bands) + 0.5) / bands * width * scale
    conds = sorted(rep["condition"].unique())
    chans = [c for c in ("live", "dead") if panels is None or c in panels]
    fig, axes = plt.subplots(1, len(chans), figsize=(PANEL[0] * len(chans), PANEL[1]), squeeze=False)
    table = []
    for ax, chan in zip(axes[0], chans):
        for i, c in enumerate(conds):
            g = rep[rep["condition"] == c].groupby("band")[chan]
            mean, sd, n = g.mean().to_numpy(), g.std(ddof=1).fillna(0).to_numpy(), int(g.size().iloc[0])
            col = cond_color(i, chan)
            ls = LINESTYLES[(i // len(CONDITION_COLORS)) % len(LINESTYLES)]  # only past 4 conditions
            ax.fill_between(centers, np.maximum(mean - sd, 0), mean + sd, color=col, alpha=0.15, lw=0)
            ax.plot(centers, mean, ls=ls, color=col, marker="o", markeredgecolor=INK,
                    markeredgewidth=1, label=f"{c} (n={n})")
            for b in range(bands):
                table.append({"area": chan, "condition": c, "band_center": round(centers[b], 1),
                              "n": n, "mean_pct_of_band": round(mean[b], 4), "sd": round(sd[b], 4)})
        ax.set_ylabel(f"{'Live' if chan == 'live' else 'Dead'} area (% of band)")
        ax.set_xlabel(f"Distance from center side ({'µm' if units == 'um' else 'px'})")
        ax.set_xlim(0, width * scale)
        ax.set_ylim(bottom=0)
        ax.legend(loc="upper right", handlelength=2.4)
    _note(fig, f"Each capture split into {bands} bands from the tube center side (left) to the outer "
          f"side (right). Dead = red pixels; live = green pixels with no red. Line: mean of {unit}s; band: SD.", -0.07)
    fig.tight_layout()
    return fig, pd.DataFrame(table)


def scatter(out_root, rows, by="condition", folder=None, units="px", fixed=True, panels=None):
    """Horizontal position against area for every colony.
    by='condition': one panel per condition, all its used captures together.
    by='capture': one panel per used capture of one folder."""
    if by == "capture":
        rows = rows[rows["folder"] == folder]
        if rows.empty:
            raise ValueError("Choose a finished folder.")
    cells = _particles(out_root, rows)
    if cells.empty:
        raise ValueError("No cells found.")
    s = cells["um"] if units == "um" else 1.0
    cells["x"] = cells["X"] * s
    cells["a"] = cells["Area"] * (s ** 2)
    keys = sorted(cells["condition"].unique()) if by == "condition" else list(rows["file"])
    keys = [k for k in keys if panels is None or k in panels]
    ncol = min(4, len(keys))
    nrow = int(np.ceil(len(keys) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(PANEL[0] * ncol, PANEL[1] * nrow), squeeze=False,
                             sharex=True, sharey=True)
    width = float(rows["width_px"].median()) * (float(rows["um_per_px"].median()) if units == "um" else 1)
    table = []
    conds = sorted(rows["condition"].unique())
    for ax, k in zip(axes.flat, keys):
        d = cells[cells["condition" if by == "condition" else "file"] == k]
        ci = conds.index(k if by == "condition" else d["condition"].iloc[0]) if len(d) else 0
        for chan in ("live", "dead"):
            col = cond_color(ci, chan)
            e = d[d["channel"] == chan]
            ax.scatter(e["x"], e["a"], s=14, marker="o", color=col, alpha=1, linewidth=0,
                       label="Green (all stained)" if chan == "live" else "Red (dead)",
                       rasterized=True)  # points as a picture: small SVG
            table.append({"panel": k, "cells": chan, "n": len(e), "median_area": round(e["a"].median(), 2)
                          if len(e) else None})
        nl, nd = (d["channel"] == "live").sum(), (d["channel"] == "dead").sum()
        if by == "condition":   # each condition has its own shades, so each panel has its own key, above the box
            ax.set_title(f"{k}: {nl:,} green, {nd:,} red", fontsize=12, loc="left")
            h1, _ = ax.get_legend_handles_labels()
            ax.legend(h1, ["Green", "Red"], loc="lower right", bbox_to_anchor=(1, 1.0), ncol=2, fontsize=10,
                      markerscale=1.8, handletextpad=0.1, columnspacing=0.8, borderaxespad=0.2)
        else:
            ax.set_title(f"{k}: {nl:,} green, {nd:,} red", fontsize=12)
    for ax in axes.flat[len(keys):]:
        ax.set_visible(False)
    unit_x, unit_a = ("µm", "µm²") if units == "um" else ("px", "px")
    note = ""
    if fixed:
        top = 800 * (float(rows["um_per_px"].median()) ** 2 if units == "um" else 1)
        axes[0, 0].set_xlim(0, width)
        axes[0, 0].set_ylim(0, top)
        over = int((cells["a"] > top).sum())
        if over:
            note = f"Area axis fixed at 0–{top:.0f} {'µm²' if units == 'um' else 'px'}: {over:,} larger colonies are off the top. "
    h, lab = axes[0, 0].get_legend_handles_labels()
    if by != "condition":
        fig.legend(h, lab, loc="upper left", ncol=2, markerscale=1.8, bbox_to_anchor=(0, 1.07),
               handletextpad=0.2)
    _note(fig, note + "Each mark is one colony from the captures used.", -0.04)
    for ax in axes[-1]:
        ax.set_xlabel(f"X position, center side to outer ({unit_x})")
    for ax in axes[:, 0]:
        ax.set_ylabel(f"Area ({unit_a})")
    fig.tight_layout()
    return fig, pd.DataFrame(table)


def make(out_root, p, only=None, panels=None):
    """Build the plot described by p (dict of options); panels picks some of its panels.
    Returns (figure, table, info)."""
    rows, done = load(out_root, only)
    if rows.empty:
        raise ValueError("No folder is saved yet. Save some on step 4 first.")
    kind = p.get("kind", "compare")
    if kind == "compare":
        split = p.get("split")
        fig, t = compare(rows, p.get("measures", "area"), p.get("unit", "sample"),
                         "sample" if split == "sample" else bool(split),
                         p.get("style", "dots"), panels)
    elif kind == "profile":
        fig, t = profile(out_root, rows, int(p.get("bands", 8)), p.get("units", "um"), p.get("unit", "sample"), panels)
    elif kind == "scatter":
        fig, t = scatter(out_root, rows, p.get("by", "condition"), p.get("folder"), p.get("units", "px"),
                         p.get("fixed", True) not in (False, "0", "false"), panels)
    else:
        raise ValueError(f"unknown plot {kind}")
    return fig, t, {"folders": done, "n_captures": len(rows)}


def to_svg(fig):
    b = io.StringIO()
    fig.savefig(b, format="svg", dpi=200)
    plt.close(fig)
    return b.getvalue()


def file_stem(p):
    kind = p.get("kind", "compare")
    parts = {"compare": [p.get("measures", "area"), "by_" + p.get("unit", "sample"),
                         {"sample": "per_sample", True: "by_position"}.get(p.get("split"), ""), p.get("style", "dots")],
             "profile": [f"{p.get('bands', 8)}_bands", p.get("units", "um"), "by_" + p.get("unit", "sample")],
             "scatter": [p.get("by", "condition"), p.get("folder", "") if p.get("by") == "capture" else "",
                         p.get("units", "px")]}[kind]
    return "_".join([kind] + [x for x in parts if x])


_cache = {}


def signature(out_root):
    """Changes whenever a folder finishes processing again."""
    return tuple(sorted((ri, os.path.getmtime(ri)) for ri in glob.glob(os.path.join(out_root, "*", "run_info.json"))))


def render(out_root, p, only=None):
    """SVG, table and info for the plot, cached until the options or the finished folders change."""
    key = (out_root, json.dumps(p, sort_keys=True), signature(out_root), tuple(sorted(only)) if only is not None else None)
    if key not in _cache:
        fig, t, info = make(out_root, p, only)
        _cache[key] = (to_svg(fig), t, info)
        while len(_cache) > 40:
            _cache.pop(next(iter(_cache)))
    return _cache[key]


def panel_ids(out_root, p, only=None):
    """The panels of a plot, each saved on its own as well: [(id for the file name, panel key)]."""
    kind = p.get("kind", "compare")
    if kind == "compare":
        if p.get("style") == "paired":
            return []
        return [(m.replace("_pct", ""), m) for m in SETS[p.get("measures", "area")]]
    if kind == "profile":
        return [("live", "live"), ("dead", "dead")]
    rows, _ = load(out_root, only)
    if p.get("by", "condition") == "capture":
        keys = list(rows[rows["folder"] == p.get("folder")]["file"])
    else:
        keys = sorted(rows["condition"].unique())
    return [("".join(ch if ch.isalnum() else "_" for ch in str(k)), k) for k in keys]


def save(out_root, p, only=None):
    """The whole figure, and each of its panels on its own (PNG and SVG), plus the CSV and options."""
    fig, t, info = make(out_root, p, only)
    d = os.path.join(out_root, "plots")
    os.makedirs(d, exist_ok=True)
    stem = os.path.join(d, file_stem(p))
    fig.savefig(stem + ".png", dpi=500)  # rasterized points are drawn at 500 dpi in the SVG too
    fig.savefig(stem + ".svg", dpi=500)
    plt.close(fig)
    out = [stem + e for e in (".png", ".svg")]
    ids = panel_ids(out_root, p, only)
    if len(ids) > 1:
        for name, key in ids:
            f1, _, _ = make(out_root, p, only, panels=[key])
            for e in (".png", ".svg"):
                f1.savefig(f"{stem}__{name}{e}", dpi=500)
                out.append(f"{stem}__{name}{e}")
            plt.close(f1)
    t.to_csv(stem + ".csv", index=False)
    with open(stem + ".json", "w") as fh:
        json.dump({"options": p, **info}, fh, indent=2)
    return [os.path.relpath(x, out_root) for x in out + [stem + ".csv", stem + ".json"]]
