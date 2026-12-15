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
import threading

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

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


# What one drawing knows besides its options: the experiment's figure settings (condition names and
# order, folders and captures left out, renamed labels, titles) and what the drawing collects on the
# way (labels used, hover marks). One drawing at a time: pyplot isn't thread-safe.
_lock = threading.RLock()
CTX = {}
FIGURE_KEYS = ("names", "order", "hide", "hide_conditions", "leave_out", "labels", "titles", "colors")


def _start(p, fig_settings, stem):
    f = fig_settings or {}
    CTX.clear()
    CTX.update({k: f.get(k) or ({} if k in ("names", "leave_out", "labels", "titles", "colors") else []) for k in FIGURE_KEYS})
    CTX.update(p=p, stem=stem, used_labels=[], marks=[], left_out=[], all=[])


def nm(c):
    """A condition's name in figures (A unless renamed)."""
    return CTX.get("names", {}).get(c) or c


def L(text, where=None):
    """A label, as renamed for this experiment. With where (e.g. "Y axis, panel 2"), the plot also
    lists it as a label you can rename there."""
    used = CTX.setdefault("used_labels", [])
    if where and text not in [u["text"] for u in used]:
        used.append({"text": text, "where": where})
    return CTX.get("labels", {}).get(text) or text


def _panel(i, n, axis):
    return f"{axis} axis" if n == 1 else f"{axis} axis, panel {i + 1}"


def corder(conds):
    order = CTX.get("order") or []
    return sorted(conds, key=lambda c: (order.index(c) if c in order else len(order), c))


def cidx(c):
    """Colour index: follows the condition (its place among all the experiment's conditions),
    so hiding or reordering one never repaints the others."""
    a = CTX.get("all") or []
    return a.index(c) if c in a else 0


def sample_label(c, sm, sep=""):
    n = nm(c)
    return f"{n}{sep}{sm}" if n == c else f"{n} {sm}"


def mark(artist, kind, tip, folder=None):
    """Give a drawn mark an id in the SVG, for hover text and click-through."""
    i = f"cpm-{len(CTX['marks'])}"
    artist.set_gid(i)
    CTX["marks"].append({"id": i, "kind": kind, "tip": tip, "open": folder})


def size():
    p = CTX.get("p") or {}
    def num(k, d, lo, hi):
        try:
            return min(hi, max(lo, float(p.get(k, d))))
        except (TypeError, ValueError):
            return d
    return num("w", 0, 0, 20), num("h", PANEL[1], 1.5, 20)


def panel_w(auto):
    w, _ = size()
    return w if w else auto


def _yaxis(ax):
    p = CTX.get("p") or {}
    mode = p.get("ymode", "zero")
    if mode == "log":
        ax.set_yscale("log", nonpositive="mask")
    elif mode == "fixed":
        try:
            lo, hi = float(p.get("ymin")), float(p.get("ymax"))
            if hi > lo:
                ax.set_ylim(lo, hi)
                return
        except (TypeError, ValueError):
            pass
        ax.set_ylim(bottom=0)
    elif mode == "fit":
        ax.margins(y=0.1)
        ax.autoscale(axis="y")
    else:
        ax.set_ylim(bottom=0)


def legend_at():
    """Where the legend goes: 'top' (in a row above the panel), 'side' (a column to its right), or
    '' for the plot's standard place."""
    v = (CTX.get("p") or {}).get("legend")
    return v if v in ("top", "side") else ""


def _legend_top(fig, ax, h, lab, **kw):
    """Legend in a row above the panel, in fewer columns if the row would be wider than the panel."""
    for n in range(min(4, len(h)), 0, -1):
        leg = ax.legend(h, lab, loc="lower left", bbox_to_anchor=(0, 1.01), ncol=n, borderaxespad=0,
                        columnspacing=1.2, **kw)
        r = fig.canvas.get_renderer()
        if leg.get_window_extent(r).width <= ax.get_window_extent(r).width:
            break


def _legend_side(fig, ax, h, lab, **kw):
    """Legend in a column to the right of the panel. The figure is widened by the legend's
    width, so the panels keep their size. Call before _note, which wraps to the figure's width."""
    leg = ax.legend(h, lab, loc="upper left", bbox_to_anchor=(1.03, 1), ncol=1, borderaxespad=0, **kw)
    w = leg.get_window_extent(fig.canvas.get_renderer()).width / fig.dpi + 0.15
    fig.set_figwidth(fig.get_figwidth() + w)


def _note(fig, text, y):
    """A grey note under the figure, wrapped to the figure's width so it never widens the image."""
    import textwrap
    width = max(40, int(fig.get_figwidth() * 13))
    if CTX.get("left_out"):
        text += " Left out of the plots: " + "; ".join(f"{k} ({r})" if r else k for k, r in CTX["left_out"]) + "."
    if (CTX.get("p") or {}).get("ymode") == "log":
        text += " Log axis: values of 0 aren't shown."
    lines = textwrap.wrap(text, width)
    fig.text(0, y - 0.045 * (len(lines) - 1), "\n".join(lines), fontsize=10, color=SOFT,
             transform=fig.transFigure, va="top")


def cond_color(c, chan="live"):
    """Condition c's colour for live or dead: the one chosen for it, else the standard olive or
    rose shade for its place (past four conditions the shades repeat)."""
    own = ((CTX.get("colors") or {}).get(c) or {}).get(chan)
    shades = DEAD_SHADES if chan == "dead" else LIVE_SHADES
    return own or shades[cidx(c) % len(shades)]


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
    parts, done, hidden, conds = [], [], [], set()
    hide, hide_c, leave = set(CTX.get("hide") or []), set(CTX.get("hide_conditions") or []), CTX.get("leave_out") or {}
    CTX["left_out"] = []
    for ri in sorted(glob.glob(os.path.join(out_root, "*", "run_info.json"))):
        d = os.path.dirname(ri)
        if only is not None and os.path.basename(d) not in only:
            continue
        sp = os.path.join(d, "summary.csv")
        if not os.path.exists(sp) or not os.path.exists(os.path.join(d, "area_profile.csv")):
            continue  # not processed yet, or processed before live/dead by area
        name = os.path.basename(d)
        conds.add(parse_name(name)[0])
        if name in hide or parse_name(name)[0] in hide_c:
            hidden.append(name)
            continue
        s = pd.read_csv(sp)
        s = s[s["use"]].copy()
        out = s["file"].map(lambda f: f"{name}/{f}" in leave)
        CTX["left_out"] += [(f"{name} {f}", leave[f"{name}/{f}"]) for f in s.loc[out, "file"]]
        s = s[~out]
        if s.empty:
            hidden.append(name)
            continue
        s["condition"], s["sample"], s["position"] = parse_name(name)
        parts.append(s)
        done.append(name)
    CTX["all"], CTX["hidden"] = sorted(conds), hidden
    return (pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()), done


def replicates(rows, measures, unit, split):
    """Mean per replicate. unit 'sample': a sample's captures from all its positions together
    (or per position when split by position); unit 'folder': one value per scan folder.
    split 'sample' (one bar per sample): one value per scan folder, i.e. per position."""
    by_pos = split is True or split == "sample" or unit == "folder"
    keys = ["condition", "sample"] + (["position"] if by_pos else [])
    g = rows.groupby(keys)
    r = g[measures].mean().reset_index()
    r["folder"] = g["folder"].first().to_numpy()
    r["n_pos"] = g["folder"].nunique().to_numpy()
    r["n_caps"] = g["file"].count().to_numpy()
    r["replicate"] = r["condition"] + r["sample"] + (("_" + r["position"]) if "position" in r else "")
    return r


def _num(v):
    try:
        return (0, int(v))
    except (TypeError, ValueError):
        return (1, str(v))


def _groups(rep, split):
    """Bars along the x axis: per condition, per condition and position, or per sample."""
    order = corder(rep["condition"].unique())
    if split == "sample":
        g = sorted({(c, sm) for c, sm in zip(rep["condition"], rep["sample"])}, key=lambda k: (order.index(k[0]), _num(k[1])))
        return g, [sample_label(c, sm) for c, sm in g], lambda df, k: df[(df["condition"] == k[0]) & (df["sample"] == k[1])]
    if split:
        g = sorted({(c, p) for c, p in zip(rep["condition"], rep["position"])}, key=lambda k: (order.index(k[0]), k[1]))
        return g, [f"{nm(c)}\n{p}" for c, p in g], lambda df, k: df[(df["condition"] == k[0]) & (df["position"] == k[1])]
    return order, [nm(c) for c in order], lambda df, k: df[df["condition"] == k]


def _x(groups, split):
    x = np.arange(len(groups), dtype=float)
    if split:  # a gap between conditions
        cond = [k[0] for k in groups]
        x = x + np.cumsum([0] + [0.6 if cond[i] != cond[i - 1] else 0 for i in range(1, len(cond))])
    return x


def _gname(k, split):
    if isinstance(k, str):
        return nm(k)
    return sample_label(*k) if split == "sample" else f"{nm(k[0])} {k[1]}"


def _dot(ax, x, y, r, m, **kw):
    """One replicate dot, with hover text and a link to its folder on step 3."""
    sc = ax.scatter([x], [y], **kw)
    where = f"{sample_label(r['condition'], r['sample'])}{' ' + r['position'] if 'position' in r and r['position'] else ''}"
    many = f"{r['n_pos']} positions, " if r["n_pos"] > 1 else ""
    mark(sc, "dot", f"{where}\n{L(MEASURES[m][0])}: {y:.3g}\n{many}{r['n_caps']} captures", r["folder"])


def _bar_tip(name, title, mean, sd, n):
    return f"{name}\n{title}\nmean {mean:.3g}, SD {sd:.3g}, n {n}"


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
    w = panel_w(max(PANEL[0], 0.55 * len(groups) + 1.8))
    fig, axes = plt.subplots(1, len(ms), figsize=(w * len(ms), size()[1]), squeeze=False)
    table = []
    rng = np.random.default_rng(0)
    for pi, (ax, m) in enumerate(zip(axes[0], ms)):
        title, _, _ = MEASURES[m]
        for xi, k in zip(x, groups):
            color = cond_color(k if isinstance(k, str) else k[0], chan_of(m))
            sub = pick(rep, k).dropna(subset=[m])
            v = sub[m].to_numpy()
            mean, sd = _stats(v)
            tip = _bar_tip(_gname(k, split), L(title), mean, sd, len(v))
            if style == "bars":
                b = ax.bar(xi, mean, width=0.6, color=color, edgecolor=INK, linewidth=1.5, zorder=1)
                mark(b.patches[0], "bar", tip)
            else:
                ln, = ax.plot([xi - 0.24, xi + 0.24], [mean, mean], color=INK, lw=2.5, solid_capstyle="butt", zorder=3)
                mark(ln, "bar", tip)
            ax.errorbar(xi, mean, yerr=sd, color=INK, capsize=7, elinewidth=ERR, capthick=ERR, zorder=3,
                        fmt="none")
            jit = rng.uniform(-0.13, 0.13, len(v))
            for j, (_, r) in enumerate(sub.iterrows()):
                _dot(ax, xi + jit[j], r[m], r, m, s=42, marker="o", color="white" if style == "bars" else color,
                     edgecolor=INK, linewidth=1, zorder=4)
            table.append({"measure": L(title), "group": _gname(k, split), "n": len(v), "mean": round(mean, 3),
                          "sd": round(sd, 3), "values": ", ".join(f"{a:.3g}" for a in v)})
        ax.set_ylabel(L(title, _panel(pi, len(ms), "Y")))
        ax.set_xticks(x, labels)
        ax.set_xlabel(L("Sample" if split == "sample" else "Condition", "X axis"))
        _yaxis(ax)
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
    fig, ax = plt.subplots(figsize=(panel_w(max(PANEL[0], 0.8 * len(groups) + 1.8)), size()[1]))
    rng = np.random.default_rng(0)
    table = []
    names = {"area": ("live", "dead"), "cells": ("green", "red")}[measures]
    leg = {}
    for j, (m, chan, name) in enumerate(((live, "live", names[0]), (dead, "dead", names[1]))):
        off = (j - 0.5) * bw
        for xi, k in zip(x, groups):
            c = k if isinstance(k, str) else k[0]
            sub = pick(rep, k).dropna(subset=[m])
            v = sub[m].to_numpy()
            mean, sd = _stats(v)
            b = ax.bar(xi + off, mean, width=bw, color=cond_color(c, chan), edgecolor=INK, linewidth=1.5,
                       zorder=1)
            leg.setdefault((c, j), b.patches[0])
            mark(b.patches[0], "bar", _bar_tip(f"{_gname(k, split)} {name}", L(MEASURES[m][0]), mean, sd, len(v)))
            ax.errorbar(xi + off, mean, yerr=sd, color=INK, capsize=5, elinewidth=ERR, capthick=ERR, zorder=3,
                        fmt="none")
            jit = rng.uniform(-0.08, 0.08, len(v))
            for i, (_, r) in enumerate(sub.iterrows()):
                _dot(ax, xi + off + jit[i], r[m], r, m, s=30, color="white", edgecolor=INK, linewidth=1, zorder=4)
            table.append({"measure": L(MEASURES[m][0]), "group": _gname(k, split), "n": len(v),
                          "mean": round(mean, 3), "sd": round(sd, 3), "values": ", ".join(f"{a:.3g}" for a in v)})
    ax.set_xticks(x, labels)
    ax.set_ylabel(L("Area, % of image" if measures == "area" else "Colonies per capture", "Y axis"))
    ax.set_xlabel(L("Sample" if split == "sample" else "Condition", "X axis"))
    _yaxis(ax)
    ax.set_xlim(x[0] - 0.6, x[-1] + 0.6)
    keys = sorted(leg, key=lambda cj: (corder(list({c for c, _ in leg})).index(cj[0]), cj[1]))
    h, lab = [leg[k] for k in keys], [f"{nm(c)} {names[j]}" for c, j in keys]
    if legend_at() == "side":
        _legend_side(fig, ax, h, lab, handlelength=1.2)
    else:
        ax.legend(h, lab, loc="lower left", bbox_to_anchor=(0, 1.01), ncol=min(4, len(keys)), borderaxespad=0,
                  handlelength=1.2, columnspacing=1.2)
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
    conds = corder(rep["condition"].unique())
    chans = [c for c in ("live", "dead") if panels is None or c in panels]
    fig, axes = plt.subplots(1, len(chans), figsize=(panel_w(PANEL[0]) * len(chans), size()[1]), squeeze=False)
    table = []
    ux = "µm" if units == "um" else "px"
    for pi, (ax, chan) in enumerate(zip(axes[0], chans)):
        for c in conds:
            i = cidx(c)
            g = rep[rep["condition"] == c].groupby("band")[chan]
            mean, sd, n = g.mean().to_numpy(), g.std(ddof=1).fillna(0).to_numpy(), int(g.size().iloc[0])
            col = cond_color(c, chan)
            ls = LINESTYLES[(i // len(CONDITION_COLORS)) % len(LINESTYLES)]  # only past 4 conditions
            ax.fill_between(centers, np.maximum(mean - sd, 0), mean + sd, color=col, alpha=0.15, lw=0)
            ax.plot(centers, mean, ls=ls, color=col, label=f"{nm(c)} (n={n})", zorder=2)
            for b in range(bands):
                pt = ax.scatter([centers[b]], [mean[b]], s=49, color=col, edgecolor=INK, linewidth=1, zorder=3)
                mark(pt, "dot", f"{nm(c)}, {centers[b]:.0f} {ux}\n{chan} area {mean[b]:.3g} % of band\nSD {sd[b]:.3g}, n {n}")
                table.append({"area": chan, "condition": nm(c), "band_center": round(centers[b], 1),
                              "n": n, "mean_pct_of_band": round(mean[b], 4), "sd": round(sd[b], 4)})
        ax.set_ylabel(L(f"{'Live' if chan == 'live' else 'Dead'} area (% of band)", _panel(pi, len(chans), "Y")))
        ax.set_xlabel(L(f"Distance from center side ({ux})", "X axis"))
        ax.set_xlim(0, width * scale)
        _yaxis(ax)
        h, lab = ax.get_legend_handles_labels()
        for hh in h:  # the key shows the line with its point marker
            hh.set_marker("o"); hh.set_markeredgecolor(INK); hh.set_markeredgewidth(1)
        if legend_at() == "top":
            _legend_top(fig, ax, h, lab, handlelength=2.4)
        elif legend_at() == "side":
            _legend_side(fig, ax, h, lab, handlelength=2.4)   # each panel has its own, and widens the figure
        else:
            ax.legend(h, lab, loc="upper right", handlelength=2.4)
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
    keys = corder(cells["condition"].unique()) if by == "condition" else list(rows["file"])
    keys = [k for k in keys if panels is None or k in panels]
    ncol = min(4, len(keys))
    nrow = int(np.ceil(len(keys) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(panel_w(PANEL[0]) * ncol, size()[1] * nrow), squeeze=False,
                             sharex=True, sharey=True)
    width = float(rows["width_px"].median()) * (float(rows["um_per_px"].median()) if units == "um" else 1)
    table = []
    side = {}   # legend beside the panels: one for the whole figure
    for ax, k in zip(axes.flat, keys):
        d = cells[cells["condition" if by == "condition" else "file"] == k]
        cond = k if by == "condition" else rows["condition"].iloc[0]
        for chan in ("live", "dead"):
            col = cond_color(cond, chan)
            e = d[d["channel"] == chan]
            ax.scatter(e["x"], e["a"], s=14, marker="o", color=col, alpha=1, linewidth=0,
                       label="Green (all stained)" if chan == "live" else "Red (dead)",
                       rasterized=True)  # points as a picture: small SVG
            table.append({"panel": nm(k) if by == "condition" else k, "cells": chan, "n": len(e), "median_area": round(e["a"].median(), 2)
                          if len(e) else None})
        nl, nd = (d["channel"] == "live").sum(), (d["channel"] == "dead").sum()
        if by == "condition":   # each condition has its own shades, so each panel has its own key, above the box
            ax.set_title(f"{nm(k)}: {nl:,} green, {nd:,} red", fontsize=12, loc="left")
            h1, _ = ax.get_legend_handles_labels()
            if legend_at() == "side":
                side.update({(f"{nm(k)} {c}" if len(keys) > 1 else c.capitalize()): hh for c, hh in zip(("green", "red"), h1)})
            else:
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
    if legend_at() == "side":
        side = side or dict(zip(lab, h))
        _legend_side(fig, axes[0, -1], list(side.values()), list(side), markerscale=1.8, handletextpad=0.2)
    elif by != "condition":
        fig.legend(h, lab, loc="upper left", ncol=2, markerscale=1.8, bbox_to_anchor=(0, 1.07),
               handletextpad=0.2)
    _note(fig, note + "Each mark is one colony from the captures used.", -0.04)
    for ax in axes[-1]:
        ax.set_xlabel(L(f"X position, center side to outer ({unit_x})", "X axis"))
    for ax in axes[:, 0]:
        ax.set_ylabel(L(f"Area ({unit_a})", "Y axis"))
    fig.tight_layout()
    return fig, pd.DataFrame(table)


def rc(p):
    """Text sizes from the chosen font size (14 pt by default, as the lab style)."""
    try:
        f = min(28.0, max(6.0, float(p.get("font", 14))))
    except (TypeError, ValueError):
        f = 14.0
    return plt.rc_context({"font.size": f, "axes.labelsize": f, "axes.titlesize": f, "xtick.labelsize": f - 2,
                           "ytick.labelsize": f - 2, "legend.fontsize": f - 3})


def _title(fig):
    t = (CTX.get("titles") or {}).get(CTX.get("stem") or "")
    if not t:
        return
    bb = fig.get_tightbbox(fig.canvas.get_renderer())
    ps = [ax.get_position() for ax in fig.axes if ax.get_visible()]   # centered over the panels, not the legend
    fig.text((min(q.x0 for q in ps) + max(q.x1 for q in ps)) / 2, bb.y1 / fig.get_figheight() + 0.015, t,
             ha="center", va="bottom",
             fontsize=plt.rcParams["font.size"] + 2)


def make(out_root, p, only=None, panels=None, fig_settings=None):
    """Build the plot described by p (dict of options); panels picks some of its panels.
    Call inside rc(p) and _lock. Returns (figure, table, info)."""
    _start(p, fig_settings, file_stem(p))
    rows, done = load(out_root, only)
    if rows.empty:
        if CTX.get("hidden"):
            raise ValueError("Every saved folder is left out of the plots. Turn some back on above.")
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
    _title(fig)
    return fig, t, {"folders": done, "data": _data_sig(out_root, done), "n_captures": len(rows), "hidden": CTX.get("hidden", []),
                    "labels": list(CTX["used_labels"]), "marks": list(CTX["marks"]),
                    "colors": {c: {ch: cond_color(c, ch) for ch in ("live", "dead")} for c in CTX["all"]},
                    "left_out": [list(x) for x in CTX["left_out"]]}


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


def _data_sig(out_root, folders):
    """Changes when any folder in the plot is processed or saved again."""
    import hashlib
    parts = []
    for f in sorted(folders):
        ri = os.path.join(out_root, f, "run_info.json")
        parts.append([f, os.path.getmtime(ri) if os.path.exists(ri) else 0])
    return hashlib.sha1(json.dumps(parts).encode()).hexdigest()[:12]


def signature(out_root):
    """Changes whenever a folder finishes processing again."""
    return tuple(sorted((ri, os.path.getmtime(ri)) for ri in glob.glob(os.path.join(out_root, "*", "run_info.json"))))


def render(out_root, p, only=None, fig_settings=None):
    """SVG, table and info for the plot, cached until the options, figure settings or the finished
    folders change."""
    key = (out_root, json.dumps(p, sort_keys=True), json.dumps(fig_settings or {}, sort_keys=True),
           signature(out_root), tuple(sorted(only)) if only is not None else None)
    if key not in _cache:
        with _lock, rc(p):
            fig, t, info = make(out_root, p, only, fig_settings=fig_settings)
            _cache[key] = (to_svg(fig), t, info)
        while len(_cache) > 40:
            _cache.pop(next(iter(_cache)))
    return _cache[key]


PANEL_NAMES = {"live_density_pct": "Live area", "dead_density_pct": "Dead area", "dead_fraction_pct": "Dead share",
               "green_count": "Green colonies", "red_count": "Red colonies", "live": "Live", "dead": "Dead"}


def clean_name(name):
    """A file name people can read: no path characters, no leading dot, at most 120 characters."""
    bad = '/\\:*?"<>|'
    n = "".join("-" if ch in bad or ord(ch) < 32 else ch for ch in str(name or "")).strip().lstrip(".").strip()
    return " ".join(n.split())[:120]


def panel_ids(out_root, p, only=None, fig_settings=None):
    """The panels of a plot, each of which can be saved on its own: [(name for the file, panel key)]."""
    kind = p.get("kind", "compare")
    if kind == "compare":
        if p.get("style") == "paired":
            return []
        return [(PANEL_NAMES[m], m) for m in SETS[p.get("measures", "area")]]
    if kind == "profile":
        return [("Live", "live"), ("Dead", "dead")]
    _start(p, fig_settings, file_stem(p))
    rows, _ = load(out_root, only)
    if p.get("by", "condition") == "capture":
        keys = list(rows[rows["folder"] == p.get("folder")]["file"])
    else:
        keys = corder(rows["condition"].unique())
    return [(clean_name(nm(k) if p.get("by", "condition") != "capture" else k), k) for k in keys]


EXPORTS = (".png", ".svg", ".pdf")
META = ".cellpipe"   # in plots/: what each saved plot is (options, figure settings, data), so the app knows it


def save(out_root, p, only=None, fig_settings=None, name=None, formats=(".png",), panels=False):
    """Save the plot as <name>.<format> for each chosen format, and (if panels) each panel on its
    own as "<name> - <panel>.<format>"; always a CSV of the numbers, and a CSV of what was left out
    if anything was. Saving under a name that exists replaces that plot's files."""
    name = clean_name(name) or file_stem(p)
    formats = [e for e in EXPORTS if e in formats] or [".png"]
    d = os.path.join(out_root, "plots")
    os.makedirs(os.path.join(d, META), exist_ok=True)
    old = saved_entry(out_root, name)
    with _lock, rc(p):
        fig, t, info = make(out_root, p, only, fig_settings=fig_settings)
        if old:
            remove_files(out_root, old)
        stem = os.path.join(d, name)
        out = []
        for e in formats:  # rasterized points are drawn at 500 dpi in the SVG and PDF too
            fig.savefig(stem + e, dpi=500)
            out.append(stem + e)
        plt.close(fig)
        ids = panel_ids(out_root, p, only, fig_settings) if panels else []
        if len(ids) > 1:
            for pname, key in ids:
                f1, _, _ = make(out_root, p, only, panels=[key], fig_settings=fig_settings)
                for e in formats:
                    f1.savefig(f"{stem} - {pname}{e}", dpi=500)
                    out.append(f"{stem} - {pname}{e}")
                plt.close(f1)
    t.to_csv(stem + ".csv", index=False)
    out.append(stem + ".csv")
    if info["left_out"]:
        pd.DataFrame(info["left_out"], columns=["capture", "reason"]).to_csv(stem + " - left out.csv", index=False)
        out.append(stem + " - left out.csv")
    import datetime
    meta = {"name": name, "saved": datetime.datetime.now().isoformat(timespec="seconds"), "options": p,
            "figure": fig_settings or {}, "data": info["data"], "formats": [e[1:] for e in formats],
            "panels": len(ids) > 1, "files": [os.path.relpath(x, d) for x in out],
            **{k: v for k, v in info.items() if k in ("folders", "n_captures", "hidden", "left_out")}}
    with open(os.path.join(d, META, name + ".json"), "w") as fh:
        json.dump(meta, fh, indent=2)
    return [os.path.relpath(x, out_root) for x in out]


def saved_list(out_root):
    """Saved plots, newest first. Plots saved before names were chosen (a <stem>.json with the
    options next to the images) are listed too, marked old."""
    d = os.path.join(out_root, "plots")
    out = []
    for m in glob.glob(os.path.join(d, META, "*.json")):
        try:
            e = json.load(open(m))
        except (OSError, ValueError):
            continue
        e["files"] = [f for f in e.get("files", []) if os.path.exists(os.path.join(d, f))]
        if e["files"]:
            out.append(e)
    for m in glob.glob(os.path.join(d, "*.json")):
        try:
            e = json.load(open(m))
        except (OSError, ValueError):
            continue
        if "options" not in e:
            continue
        stem = os.path.splitext(os.path.basename(m))[0]
        files = sorted(f for f in (os.path.basename(x) for x in glob.glob(os.path.join(d, glob.escape(stem) + "*")))
                       if (f.startswith(stem + ".") or f.startswith(stem + "__")) and not f.endswith(".json"))
        import datetime
        out.append({"name": stem, "old": True, "options": e["options"], "figure": e.get("figure"),
                    "saved": datetime.datetime.fromtimestamp(os.path.getmtime(m)).isoformat(timespec="seconds"),
                    "formats": sorted({os.path.splitext(f)[1][1:] for f in files if f.startswith(stem + ".")} - {"csv"}),
                    "panels": any(f.startswith(stem + "__") for f in files), "files": files + [os.path.basename(m)]})
    for e in out:
        imgs = [f for f in e["files"] if f in (e["name"] + ".png", e["name"] + ".svg")]
        e["preview"] = imgs[0] if imgs else None
    return sorted(out, key=lambda e: e["saved"], reverse=True)


def saved_entry(out_root, name):
    return next((e for e in saved_list(out_root) if e["name"] == name), None)


def remove_files(out_root, e, trash=None):
    """Remove a saved plot's files (and its note in plots/.cellpipe). trash(path) moves a file to
    the Trash; without it the files are deleted (used when a save replaces them)."""
    d = os.path.join(out_root, "plots")
    paths = [os.path.join(d, f) for f in e["files"]]
    if not e.get("old"):
        paths.append(os.path.join(d, META, e["name"] + ".json"))
    for f in paths:
        if os.path.exists(f):
            (trash or os.remove)(f)


def saved_state(entries, p, fig_settings, data):
    """Is the plot on screen saved? The newest saved plot with the same options: 'saved' if its
    figure settings and data are the same too, else 'changed'."""
    key = json.dumps(p, sort_keys=True)
    for e in entries:
        if json.dumps(e.get("options"), sort_keys=True) == key:
            same = (e.get("old") or json.dumps(e.get("figure") or {}, sort_keys=True) == json.dumps(fig_settings or {}, sort_keys=True)) \
                and (e.get("old") or e.get("data") == data)
            return {"name": e["name"], "saved": e["saved"], "state": "saved" if same else "changed", "old": bool(e.get("old"))}
    return None
