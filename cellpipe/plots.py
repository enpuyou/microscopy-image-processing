"""Plots from finished results folders (the app's step 6).

Every plot comes with the table of numbers it shows, and can be saved to <results>/plots/
as PNG (500 dpi), SVG and CSV.

Style follows the lab's research_publication.mplstyle: a full black box, no grid, black outward
ticks on the left and bottom, bars with a black outline, black capped error bars.

Plots:
    compare   conditions side by side (e.g. all A against all B), one panel per measure.
              Dots are replicates (samples, or folders), with mean and SD.
    days      change over the days in the folder names: one line per condition through the daily
              means, or bars side by side, with p-values between two conditions. Dots are replicates; they aren't joined, as each day has its own samples.
              Scans without a condition (D0_r1) are the shared start of every line.
    profile   cells per capture across the image, from the tube center (left) to the outer
              layer (right), one line per condition: live in one plot and dead in another, or one
              plot per condition with its live and dead lines, or everything in one plot.
    scatter   each colony's horizontal position against its area.
"""
import glob
import hashlib
import io
import json
import os
import threading

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.transforms import ScaledTranslation  # noqa: E402
from scipy.stats import ttest_ind  # noqa: E402

from . import core, pipeline, survey  # noqa: E402

# Olive for live, rose for dead; dark for the first condition, light for the second (the lab's
# palette), then an in-between and a lighter step for a third and fourth condition.
LIVE_SHADES = ["#545A1F", "#BCC282", "#888E50", "#DFE2C0"]
DEAD_SHADES = ["#A83A55", "#ECB0BC", "#CA7588", "#F6D8DE"]
LIVE, DEAD = LIVE_SHADES[0], DEAD_SHADES[0]
CONDITION_COLORS = LIVE_SHADES
INK, SOFT = "#000000", "#555555"
FRAME = 2.0          # box and tick width (pt)
ERR = 1.5            # error bars, thinner than the box
SMALLEST = 6.0       # pt: matplotlib can't draw Helvetica of the Mac below 5.6 ("failed to load glyph")
PANEL = (4.6, 4.8)   # inches per panel: a little taller than wide
LINESTYLES = ["-", "--", ":", "-."]
SHARED = "#A6A6A6"   # bar of the shared start
MARKERS = ["o", "s", "^", "D"]       # the plot over days, where conditions share a panel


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
    """The chosen order, else the shared start, then by condition and day."""
    order, parts = CTX.get("order") or [], CTX.get("parts") or {}
    def key(c):
        cond, day = parts.get(c, (c, ""))
        return (order.index(c) if c in order else len(order), cond if day else c, core.natural_key(day or ""), c)
    return sorted(conds, key=key)


def cidx(c):
    """Colour index: follows the condition (its place among all the experiment's conditions),
    so hiding or reordering one never repaints the others."""
    a = CTX.get("all") or []
    return a.index(c) if c in a else 0


def sample_label(c, sm, sep=""):
    n = nm(c)
    return f"{n}{sep}{sm}" if n == c and len(c) == 1 else f"{n} {sm}"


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


def _fit_labels(fig, axes):
    """Condition names under the axis that would touch each other: in lines if their words fit, else
    slanted. Nothing changes if they fit as they are. Call after the limits and tight_layout are set."""
    import textwrap
    r, changed = fig.canvas.get_renderer(), False
    for ax in axes:
        ticks = [t for t in ax.get_xticklabels() if t.get_text()]
        if len(ticks) < 2:
            continue
        xs = ax.transData.transform([(v, ax.get_ylim()[1]) for v in ax.get_xticks()])[:, 0]
        room = float(np.diff(xs).min())
        wide = max(t.get_window_extent(r).width for t in ticks)
        if wide <= 0.97 * room:
            continue
        changed = True
        names = [t.get_text() for t in ticks]
        letter = wide / max(len(line) for n in names for line in n.split("\n"))
        fit = int(0.95 * room / letter)
        wrapped = ["\n".join(textwrap.fill(p, fit, break_long_words=False) for p in n.split("\n")) for n in names] if fit > 3 else names
        if max(len(line) for n in wrapped for line in n.split("\n")) <= fit and max(n.count("\n") for n in wrapped) < 4:
            ax.set_xticks(ax.get_xticks(), wrapped)
            continue
        size_ = min(ticks[0].get_fontsize(), max(SMALLEST, 0.8 * room * 72 / fig.dpi))
        ax.set_xticks(ax.get_xticks(), [textwrap.fill(n.replace("\n", " "), 30) if room > 2.6 * size_ * fig.dpi / 72 else n.replace("\n", " ") for n in names],
                      rotation=40 if room > 1.6 * size_ * fig.dpi / 72 else 90, ha="right" if room > 1.6 * size_ * fig.dpi / 72 else "center",
                      rotation_mode="anchor" if room > 1.6 * size_ * fig.dpi / 72 else "default", fontsize=size_)
    if changed:
        fig.tight_layout()


ROW = 19      # inches (4 standard 4.6 in panels fit): a row of panels no wider than this; more panels go on the next row


def _cols(n, w=0):
    """Panels in a row: as many as chosen under Per row (cols). Else: one a row when a panel is wider than 9 in; all of
    them up to 4 (as before rows came); past 4, 3 or 4 a row (2 or 3 for wide panels, so a row stays within ROW),
    whichever leaves fewer empty places."""
    try:
        chosen = int(float((CTX.get("p") or {}).get("cols") or 0))
    except (TypeError, ValueError):
        chosen = 0
    if chosen > 0:
        return max(1, min(n, chosen))
    if w > 9:
        return 1
    if n <= 4:
        return n
    cap = max(2, min(4, int(ROW // w))) if w else 4
    return min([cap] if cap <= 2 else [cap - 1, cap], key=lambda c: (-n % c, c if cap == 4 else -c))     # a tie: 3 of 4 as before, else the wider row


def _grid(n, w, **kw):
    """n panels of width w in rows of _cols; the places left empty in the last row are hidden."""
    ncol = _cols(n, w)
    nrow = -(-n // ncol)
    fig, axes = plt.subplots(nrow, ncol, figsize=(w * ncol, size()[1] * nrow), squeeze=False, **kw)
    for ax in axes.flat[n:]:
        ax.set_visible(False)
    return fig, axes


def _yaxis(ax):
    p = CTX.get("p") or {}
    mode = p.get("ymode", "zero")
    if mode == "log":
        ax.set_yscale("log", nonpositive="mask")
    elif mode == "fixed":
        try:
            lo, hi = float(p.get("ymin") or 0), float(p.get("ymax") or 0)
            if hi > lo:
                ax.set_ylim(lo, hi)
                return
            if not hi and lo < ax.get_ylim()[1]:   # only the lower end was typed: the plot picks the upper one
                ax.set_ylim(bottom=lo)
                return
        except (TypeError, ValueError):
            pass
        ax.set_ylim(bottom=0)
    elif mode == "fit":
        ax.margins(y=0.1)
        ax.autoscale(axis="y")
    else:
        ax.set_ylim(bottom=0)


def legend_at(entries=0, many=5):
    """Where the legend goes: 'top' (in a row above the panel), 'side' (a column to its right), 'off'
    (none; the line plots only), or '' for the plot's standard place, which is the side when there are many entries."""
    v = (CTX.get("p") or {}).get("legend")
    v = v if v in ("top", "side", "off") else "side" if entries >= many else ""
    CTX["legend"] = v
    return v


def _legend_top(fig, ax, h, lab, **kw):
    """Legend in a row above the panel, in fewer columns if the row would be wider than the panel."""
    for n in range(min(4, len(h)), 0, -1):
        leg = ax.legend(h, lab, loc="lower left", bbox_to_anchor=(0, 1.01), ncol=n, borderaxespad=0,
                        columnspacing=1.2, **kw)
        r = fig.canvas.get_renderer()
        if leg.get_window_extent(r).width <= ax.get_window_extent(r).width:
            break


def _legend_side(fig, ax, h, lab, widen=True, **kw):
    """Legend in a column to the right of the panel. The figure is widened by the legend's
    width, so the panels keep their size (once per column: widen=False for the panels below the first row).
    Call before _note, which wraps to the figure's width."""
    leg = ax.legend(h, lab, loc="upper left", bbox_to_anchor=(1.03, 1), ncol=1, borderaxespad=0, **kw)
    if widen:
        w = leg.get_window_extent(fig.canvas.get_renderer()).width / fig.dpi + 0.15
        fig.set_figwidth(fig.get_figwidth() + w)


LS_WORDS = {"-": "solid line", "--": "dashed line", ":": "dotted line"}
MK_WORDS = {"o": "dots", "^": "triangles", "s": "squares", "none": ""}


def look(p=None):
    """How the line plots draw their lines, as chosen under Lines (None: the plot's standard).
    ls/mk per channel; lw line width (pt); ms marker area factor; spread 'band', 'bars' or 'none'; err 'sd' or 'sem'."""
    p = CTX.get("p") if p is None else p
    p = {k: v for k, v in (p or {}).items() if isinstance(v, str)}    # anything else is not a choice of these
    one = lambda k, ok: p.get(k) if p.get(k) in ok else None
    return {"ls": {c: one("ls_" + c, LS_WORDS) for c in ("live", "dead")},
            "mk": {c: one("mk_" + c, MK_WORDS) for c in ("live", "dead")},
            "lw": {"thin": 1.5, "thick": 3.5}.get(p.get("lw"), plt.rcParams["lines.linewidth"]),
            "ms": {"small": 0.55, "large": 1.7}.get(p.get("ms"), 1.0),
            "spread": p.get("spread") if p.get("spread") in ("bars", "none") else "band",
            "err": "sem" if p.get("err") == "sem" else "sd"}


def _err(sd, n, how):
    return sd / np.sqrt(n) if how == "sem" and n > 0 else sd


def _line_words(ls, mk):
    """'Dashed line with triangles'; mk None when the markers vary."""
    return (LS_WORDS[ls] + (f" with {MK_WORDS[mk]}" if mk and MK_WORDS[mk] else "")).capitalize()


def _note(fig, text):
    """A grey note under everything else in the figure, wrapped to its width so it never widens the image."""
    import textwrap
    width = max(40, int(fig.get_figwidth() * 13))
    if CTX.get("left_out"):
        out = CTX["left_out"]
        text += (" Left out of the plots: " + "; ".join(f"{k} ({r})" if r else k for k, r in out) + "." if len(out) <= 12 else
                 f" {len(out)} captures were left out of the plots (listed in the file of left-out captures).")
    text += "".join(" " + c for c in CTX.get("short_cautions") or [])
    if (CTX.get("p") or {}).get("ymode") == "log":
        text += " Log axis: values of 0 aren't shown."
    bottom = fig.get_tightbbox(fig.canvas.get_renderer()).y0       # in inches, as the text below the axes needs
    fig.text(0, (bottom - 0.25) / fig.get_figheight(), "\n".join(textwrap.wrap(text, width)), fontsize=10, color=SOFT,
             transform=fig.transFigure, va="top", linespacing=1.35)


def cond_color(c, chan="live"):
    """Condition c's colour for live or dead: the one chosen for it, else the standard olive or
    rose shade for its place (past four conditions the shades repeat). A condition keeps its colour
    on every day, and the shared start is grey."""
    colors, lines = CTX.get("colors") or {}, CTX.get("lines") or []
    base, day = (CTX.get("parts") or {}).get(c, (c, ""))
    own = (colors.get(c) or {}).get(chan) or (colors.get(base) or {}).get(chan)
    if own:
        return own
    shades = DEAD_SHADES if chan == "dead" else LIVE_SHADES
    if day and lines and not base:
        return SHARED
    return shades[(lines.index(base) if base in lines else cidx(c)) % len(shades)]


def chan_of(measure):
    return "dead" if measure in ("dead_density_pct", "dead_fraction_pct", "red_count") else "live"

# Live/dead by area (pixel labels from the raw thresholds): red = dead, green without red = live.
MEASURES = {
    "live_density_pct": ("Live area, % of image", LIVE, "o"),
    "dead_density_pct": ("Dead area, % of image", DEAD, "^"),
    "dead_fraction_pct": ("Dead, % of stained area", DEAD, "^"),
    "stained_density_pct": ("Stained area, % of image", LIVE, "o"),
    "green_count": ("Green colonies per capture", LIVE, "o"),
    "red_count": ("Red colonies per capture", DEAD, "^"),
}
SETS = {"area": ["live_density_pct", "dead_density_pct", "dead_fraction_pct"], "cells": ["green_count", "red_count"]}
GREEN_SETS = {"area": ["stained_density_pct"], "cells": ["green_count"]}      # scans without red


def green_only(rows):
    """Most captures in the plot have no red channel: stained area instead of live and dead. (Most, as
    in survey.has_red: one misplaced file doesn't change every plot.)"""
    return "red_count" not in rows or 2 * rows["red_count"].notna().sum() < len(rows)


def sets(rows):
    return GREEN_SETS if green_only(rows) else SETS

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


def _choices(out_root):
    """(corrections to how the folder names are read, labels typed in for single folders), made on step 1."""
    try:
        with open(os.path.join(out_root, "cellpipe_settings.json")) as fh:
            s = json.load(fh)
        return s.get("names") or {}, s.get("labels") or {}
    except (OSError, ValueError, AttributeError):
        return {}, {}


def load(out_root, only=None):
    """Used captures of every finished folder (or only the named ones), with condition, sample
    and position columns. Returns (rows, finished folder names)."""
    parts, done, hidden, conds, ways, lines, groups, counted, fixed, raw = [], [], [], set(), set(), set(), {}, {}, set(), set()
    hide, hide_c, leave = set(CTX.get("hide") or []), set(CTX.get("hide_conditions") or []), CTX.get("leave_out") or {}
    CTX["left_out"] = []
    infos = sorted(core.matching(out_root, "*", "run_info.json"))
    names = survey.read_names([os.path.basename(os.path.dirname(p)) for p in infos], *_choices(out_root))[0]
    for ri in infos:
        d = os.path.dirname(ri)
        if only is not None and core.same(os.path.basename(d)) not in {core.same(n) for n in only}:
            continue
        sp = os.path.join(d, "summary.csv")
        if not os.path.exists(sp) or not os.path.exists(os.path.join(d, "area_profile.csv")):
            continue  # not processed yet, or processed before live/dead by area
        name = os.path.basename(d)
        cond = survey.group_label(names[name])
        conds.add(cond)
        groups[cond] = (names[name]["condition"], names[name]["day"])
        if names[name]["day"] and names[name]["condition"]:
            lines.add(names[name]["condition"])
        if name in hide or cond in hide_c:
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
        s["condition"], s["sample"], s["position"] = cond, names[name]["sample"], names[name]["position"]
        s["line"], s["day"] = names[name]["condition"], names[name]["day"]
        parts.append(s)
        done.append(name)
        with open(ri) as fh:
            info = json.load(fh)
        ways.add(info["settings"].get("layout", "tube"))
        if info["settings"].get("threshold") == "fixed":
            fixed.add(name)
        elif info["settings"].get("threshold_on") == "raw":     # how it looks doesn't matter there
            raw.add(name)
        counted.setdefault(pipeline.counted_by(info["settings"], "red_count" in s), []).append(name)
    CTX["all"], CTX["hidden"] = sorted(conds), hidden
    CTX["lines"], CTX["parts"] = sorted(lines - conds), groups
    CTX["spots"] = ways == {"spots"}       # not turned: left and right mean nothing
    CTX["cautions"], CTX["short_cautions"] = [], []     # the short ones are in the note, so a saved plot keeps them
    hazy = [[r["folder"], r["file"]] for p in parts for _, r in p.iterrows()
            if any(pd.notna(r.get(f"{c}_background_top")) and pd.notna(r.get(f"{c}_threshold"))
                   and r[f"{c}_background_top"] > r[f"{c}_threshold"] for c in ("green", "red"))]
    if hazy:
        many = len(hazy) > 1
        CTX["cautions"].append(dict(rule="background", text=f"Bright background in {len(hazy)} image{'s' if many else ''}",
                                    why="The background is brighter than the cutoff, so noise counts too.", images=hazy))
        CTX["short_cautions"].append(f"{len(hazy)} image{'s have' if many else ' has'} background brighter than the cutoff.")
    adjusted = [(p, [[r.folder, r.file] for r in p[p["display_adjusted"].astype(str) == "True"].itertuples()])
                for p in parts if "display_adjusted" in p]
    own = [x for p, a in adjusted if p["folder"].iloc[0] not in raw for x in a]
    level = [x for x in own if x[0] in fixed]
    if len(counted) > 1:
        CTX["cautions"].append(dict(rule="counting", text="Folders counted in different ways", images=[],
                                    why=". ".join(f"{how}: {', '.join(n)}" for how, n in counted.items())
                                    + ". Process them again with the same settings before comparing them."))
        CTX["short_cautions"].append("Folders were counted in different ways, so they can't be compared.")
    if own:
        many = len(own) > 1
        CTX["cautions"].append(dict(rule="cutoff", text=f"Own cutoff in {len(own)} image{'s' if many else ''}", images=own,
                                    why="Brightness or contrast was changed on step 3, so what counts as stained differs from the other images."))
        if level:       # with Fiji's method every image has its own, so a saved plot doesn't need to say it
            CTX["short_cautions"].append(f"{len(level)} image{'s have their' if len(level) > 1 else ' has its'} own cutoff.")
    return (pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()), done


def replicates(rows, measures, unit, split, how="mean"):
    """Mean (or median) per replicate. unit 'sample': a sample's captures from all its positions together
    (or per position when split by position); unit 'folder': one value per scan folder.
    split 'sample' (one bar per sample): one value per scan folder, i.e. per position."""
    by_pos = split is True or split == "sample" or unit == "folder"
    keys = ["condition", "sample"] + (["position"] if by_pos else [])
    g = rows.groupby(keys)
    r = g[measures].agg(how).reset_index()
    r["folder"] = g["folder"].first().to_numpy()
    r["n_pos"] = g["folder"].nunique().to_numpy()
    r["n_caps"] = g["file"].count().to_numpy()
    r["replicate"] = [sample_label(c, sm) if len(c) > 1 else c + sm for c, sm in zip(r["condition"], r["sample"])]
    r["replicate"] = r["replicate"] + (("_" + r["position"]) if "position" in r else "")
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


def _dot(ax, x, y, r, m, where=None, **kw):
    """One replicate dot, with hover text and a link to its folder on step 3."""
    sc = ax.scatter([x], [y], **kw)
    where = where or f"{sample_label(r['condition'], r['sample'])}{' ' + r['position'] if 'position' in r and r['position'] else ''}"
    many = f"{r['n_pos']} positions, " if r["n_pos"] > 1 else ""
    mark(sc, "dot", f"{where}\n{L(MEASURES[m][0])}: {y:.3g}\n{many}{r['n_caps']} captures", r["folder"])


def _bar_tip(name, title, mean, sd, n):
    return f"{name}\n{title}\nmean {mean:.3g}, SD {sd:.3g}, n {n}"


def _stats(v):
    return (v.mean(), v.std(ddof=1) if len(v) > 1 else 0.0) if len(v) else (np.nan, np.nan)


def _n_text(table, per, what):
    """"n = 3 samples per group", with the groups that have another number."""
    ns = {}
    for t in table:
        ns.setdefault(t["n"], {})[per(t)] = None
    if not ns:
        return ""
    usual = max(ns, key=lambda n: len(ns[n]))
    odd = [f"{n} for {', '.join(g)}" if len(g) <= 8 else f"{n} for {len(g)} groups" for n, g in sorted(ns.items()) if n != usual]
    return f"n = {usual} {what}" + (f" ({'; '.join(odd)})" if odd else "") + "."


def _what(unit, split):
    if split == "sample":
        return "scan folder (one position of the sample)", "positions"
    return ("sample (its captures averaged)", "samples") if unit == "sample" else ("scan folder", "scan folders")


def compare(rows, measures="area", unit="sample", split=False, style="dots", panels=None):
    """Conditions side by side. style 'dots' or 'bars': one panel per measure, coloured by
    condition. style 'paired': one panel, live and dead bars next to each other per group."""
    if style == "paired" and not green_only(rows):
        return paired(rows, measures, unit, split)
    style = "bars" if style == "paired" else style
    ms = [m for m in sets(rows)[measures] if panels is None or m in panels]
    rep = replicates(rows, ms, unit, split)
    groups, labels, pick = _groups(rep, split)
    x = _x(groups, split)
    w = panel_w(min(14, max(PANEL[0], 0.55 * len(groups) + 1.8)))
    fig, axes = _grid(len(ms), w)
    table = []
    rng = np.random.default_rng(0)
    for pi, (ax, m) in enumerate(zip(axes.flat, ms)):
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
            + _n_text(table, lambda t: t["group"], f"{many} per group"))
    fig.tight_layout()
    _fit_labels(fig, axes.flat)
    _note(fig, note)
    return fig, pd.DataFrame(table)


def _day_places(days):
    """{day: place on the x axis}: to scale if every day is a number, else evenly spaced in order."""
    try:
        return {d: float(d) for d in days}
    except ValueError:
        return {d: float(i) for i, d in enumerate(sorted(days, key=core.natural_key))}


def _p_text(p):
    stars = "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else "ns"
    return ("p < 0.0001" if p < 0.0001 else f"p = {p:.4f}") + f"\n{stars}"


def _bracket(ax, x0, x1, top, text):
    """A bracket over two groups, a fixed distance above top, whatever the y axis."""
    up = ax.transData + ScaledTranslation(0, 8 / 72, ax.figure.dpi_scale_trans)
    ax.plot([x0, x1], [top, top], color=INK, lw=1.2, transform=up, zorder=5)
    ax.annotate(text, ((x0 + x1) / 2, top), xytext=(0, 11), textcoords="offset points", ha="center", va="bottom",
                fontsize=max(SMALLEST, plt.rcParams["font.size"] - 4), linespacing=1.1, annotation_clip=True)


def over_days(rows, measures="area", panels=None, style="lines", value="mean", pvalues=True):
    """Conditions over the days, with a dot per sample and SD error bars. style 'lines': a line per
    condition through the mean of each day, days to scale; 'bars': bars side by side for each day.
    value: a sample is the 'mean' or the 'median' of its captures. pvalues: Welch's t-test between
    the conditions on each day, if there are exactly two.
    Scans without a condition from before a condition's first day are the shared start."""
    rows = rows[rows["day"] != ""]
    place = dict(sorted(_day_places(rows["day"].unique()).items(), key=lambda kv: kv[1]))
    if len(place) < 2:
        raise ValueError("This plot needs saved folders from at least two days.")
    bars = style == "bars"
    if bars:
        place = {d: float(i) for i, d in enumerate(place)}
    ms = [m for m in sets(rows)[measures] if panels is None or m in panels]
    rep = replicates(rows, ms, "sample", False, "median" if value == "median" else "mean")
    of = {g: (c, d) for g, c, d in zip(rows["condition"], rows["line"], rows["day"])}
    rep["line"], rep["day"] = [of[g][0] for g in rep["condition"]], [of[g][1] for g in rep["condition"]]
    rep["x"] = rep["day"].map(place)
    lines = list(dict.fromkeys(of[g][0] for g in corder(of) if of[g][0]))
    first = {c: rep.loc[rep["line"] == c, "x"].min() for c in lines}
    start = {x for x in rep.loc[rep["line"] == "", "x"] if any(x < f for f in first.values())}
    xs = sorted(place.values())
    gap = min(b - a for a, b in zip(xs, xs[1:]))
    step = gap * (0.8 / max(len(lines), 2) if bars else min(0.12, 0.5 / max(len(lines), 1)))
    offset = {c: (i - (len(lines) - 1) / 2) * step for i, c in enumerate(lines)} | {"": 0}
    shape = {c: "o" if bars else MARKERS[(i + i // 4) % 4] for i, c in enumerate(lines)} | {"": "o"}      # past four conditions
    dash = {c: LINESTYLES[i // 4 % 4] for i, c in enumerate(lines)} | {"": "-"}                              # the colors repeat
    hatch = {c: (None, "//", "..", "xx")[i // 4 % 4] for i, c in enumerate(lines)} | {"": None}
    half = 0.5 * step if bars else 0.05 * gap
    w = panel_w(min(14, max(PANEL[0], 1.1 * len(xs) + 1.2, 0.16 * len(xs) * len(lines) if len(lines) > 4 else 0)))
    fig, axes = _grid(len(ms), w)
    rng = np.random.default_rng(0)
    table, tested, untested = [], False, {}
    LK = look()
    for pi, (ax, m) in enumerate(zip(axes.flat, ms)):
        title, chan = MEASURES[m][0], chan_of(m)
        ok = rep.dropna(subset=[m])
        vals = {k: v.to_numpy() for k, v in ok.groupby(["line", "x"])[m]}
        stat = {k: (*_stats(v), len(v)) for k, v in vals.items()}
        ps = {}
        if pvalues and len(lines) == 2:
            for x in xs:
                a, b = (vals.get((c, x), []) for c in lines)
                if len(a) > 1 and len(b) > 1 and (np.ptp(a) or np.ptp(b)):
                    ps[x] = float(ttest_ind(a, b, equal_var=False).pvalue)
                elif (len(a) or len(b)) and min(len(a), len(b)) < 2:
                    untested[next(d for d, v in place.items() if v == x)] = None
        if not bars:
            for i, c in enumerate(lines or [""]):      # side by side, so dots and error bars don't cover each other
                pts = [(x + offset[ln], v[0]) for (ln, x), v in sorted(stat.items(), key=lambda kv: kv[0][1])
                       if ln == c or (ln == "" and x < first[c])]
                ax.plot(*zip(*pts), color=cond_color(c, chan), ls=dash[c], lw=LK["lw"], zorder=2, label=nm(c))
        for i, c in enumerate(lines):
            L(nm(c), f"Legend, {'color' if bars else 'line'} {i + 1}")
        for (ln, x), (mean, sd, n) in sorted(stat.items(), key=lambda kv: (kv[0][1], kv[0][0])):
            at = x + offset[ln]
            color = cond_color(ln, chan) if ln or not lines else SHARED if bars else "white"
            day = next(d for d, v in place.items() if v == x)
            name = f"{L(nm(ln))}, day {day}" if ln else f"Day {day}" + (", shared start" if x in start else "")
            if bars:
                top = ax.bar(at, mean, width=2 * half, color=color, edgecolor=INK, linewidth=1.5, zorder=1, hatch=hatch[ln]).patches[0]
            else:
                top, = ax.plot([at - half, at + half], [mean, mean], color=INK, lw=2.5, solid_capstyle="butt", zorder=3)
            mark(top, "bar", _bar_tip(name, L(title), mean, sd, n))
            ax.errorbar(at, mean, yerr=_err(sd, n, LK["err"]), color=INK, capsize=5, elinewidth=ERR, capthick=ERR, zorder=3, fmt="none")
            sub = ok[(ok["line"] == ln) & (ok["x"] == x)]
            for j, (_, r) in zip(rng.uniform(-0.03, 0.03, len(sub)) * gap, sub.iterrows()):
                _dot(ax, at + j, r[m], r, m, where=f"{name}, sample {r['sample']}", s=36 if bars else 42,
                     color="white" if bars else color, edgecolor=INK, linewidth=1, marker=shape[ln], zorder=4)
            table.append({"measure": L(title), "condition": L(nm(ln)) if ln else "shared start" if x in start else "none",
                          "day": day, "n": n, "mean": round(mean, 3), "sd": round(sd, 3),
                          **({"sem": round(_err(sd, n, "sem"), 3)} if LK["err"] == "sem" else {}),
                          "values": ", ".join(f"{a:.3g}" for a in sub[m]),
                          **({"p_between_conditions": round(ps[x], 4) if ln and x in ps else None} if pvalues and len(lines) == 2 else {})})
        ax.set_ylabel(L(title, _panel(pi, len(ms), "Y")))
        ax.set_xlabel(L("Day", "X axis"))
        ax.set_xticks(list(place.values()), list(place))
        ax.set_xlim(xs[0] - (0.6 if bars else 0.3) * gap, xs[-1] + (0.6 if bars else 0.3) * gap)
        _yaxis(ax)
        if ps:
            tested = True
            tops = {x: max(max(vals[c, x].max(), stat[c, x][0] + stat[c, x][1]) for c in lines) for x in ps}
            mode, (lo, hi) = (CTX.get("p") or {}).get("ymode", "zero"), ax.get_ylim()
            room = min(0.6, 50 / (size()[1] * 72 * 0.75))      # 50 pt for the highest bracket and its text
            if mode == "log":
                ax.set_ylim(top=max(hi, lo * (max(tops.values()) / lo) ** (1 / (1 - room))))
            elif mode != "fixed":
                ax.set_ylim(top=max(hi, lo + (max(tops.values()) - lo) / (1 - room)))
            for x, p in ps.items():
                _bracket(ax, x + offset[lines[0]], x + offset[lines[1]], tops[x], _p_text(p))
        key = lambda c, color, label: (Patch(facecolor=color, edgecolor=INK, label=label, hatch=hatch[c]) if bars else
                                       Line2D([], [], color=color, ls=dash[c] if c else "", marker=shape[c], markeredgecolor=INK, label=label))
        h = [key(c, cond_color(c, chan), L(nm(c))) for c in lines]
        if start:
            h.append(key("", SHARED if bars else "white", L("Shared start", "Legend, start")))
        if h and legend_at(len(h)) != "off":
            if legend_at(len(h)) == "side":
                _legend_side(fig, ax, h, [x.get_label() for x in h], widen=pi < axes.shape[1], handlelength=1.2 if bars else 2.2)
            else:
                _legend_top(fig, ax, h, [x.get_label() for x in h], handlelength=1.2 if bars else 2.2)
    fig.tight_layout()
    _note(fig, f"Each dot is one sample ({'median' if value == 'median' else 'mean'} of its captures). "
          + ("Bar: mean of the samples. " if bars else "Line: through the mean of each day; samples aren't followed from day to day. ")
          + ("Error bars: SEM of the samples. " if LK["err"] == "sem" else "Error bars: SD between samples. ")
          + _n_text(table, lambda t: f"{'' if t['condition'] in ('none', 'shared start') else t['condition'] + ' '}day {t['day']}", "samples per group and day")
          + (f" p: Welch's t-test between {' and '.join(L(nm(c)) for c in lines)} on that day, not corrected for testing several days; "
             "* p < 0.05, ** p < 0.01, *** p < 0.001, ns not significant." if tested else "")
          + (f" No p-value for day {' and '.join(untested)}: that needs at least 2 samples in each group." if untested else ""))
    return fig, pd.DataFrame(table)


def paired(rows, measures="area", unit="sample", split=False):
    """Live and dead bars next to each other for each group (as the lab's older bar plots), with
    replicate dots and capped SD error bars."""
    live, dead = SETS[measures][:2]          # live/dead area, or green/red colonies
    rep = replicates(rows, [live, dead], unit, split)
    groups, labels, pick = _groups(rep, split)
    x = _x(groups, split)
    bw = 0.38
    fig, ax = plt.subplots(figsize=(panel_w(min(20, max(PANEL[0], 0.8 * len(groups) + 1.8))), size()[1]))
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
    where = legend_at(len(keys) // 2)
    if where == "side":
        _legend_side(fig, ax, h, lab, handlelength=1.2)
    elif len(keys) > 4:
        _legend_top(fig, ax, h, lab, handlelength=1.2)
    else:
        ax.legend(h, lab, loc="lower left", bbox_to_anchor=(0, 1.01), ncol=min(4, len(keys)), borderaxespad=0,
                  handlelength=1.2, columnspacing=1.2)
    one, many = _what(unit, split)
    fig.tight_layout()
    _fit_labels(fig, [ax])
    _note(fig, f"Each dot is one {one}. Bar: mean; error bars: SD between {many}. "
          + _n_text(table, lambda t: t["group"], f"{many} per group"))
    return fig, pd.DataFrame(table)


def _particles(out_root, rows):
    """All cells from the used captures: folder, file, condition, channel, X, Area, width, um_per_px."""
    parts = []
    for r in rows.itertuples():
        for color, chan in (("green", "live"), ("red", "dead")):     # without red there is no red file
            p = core.result_file(os.path.join(out_root, r.folder, "particles", f"{r.file}_{color}.csv"))
            if os.path.exists(p):
                d = pd.read_csv(p, usecols=["Area", "X", "Y"])
                d["folder"], d["file"], d["condition"], d["sample"] = r.folder, r.file, r.condition, r.sample
                d["position"], d["channel"], d["width"], d["um"] = r.position, chan, r.width_px, r.um_per_px
                parts.append(d)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


GROUPS = ("channel", "condition", "all")   # live in one plot and dead in another; one plot per group; all in one
SPLIT_MARKERS = (["o", "s", "D", "P", "X", "h"], ["^", "v", "<", ">", "d", "*"])   # live, dead: groups of one condition


def split_of(p):
    """What a line, bar or panel stands for, as on 'Bars for': False per condition, True per
    condition and position, 'sample' per sample."""
    v = (p or {}).get("split")
    return "sample" if v == "sample" else v is True or v in ("1", "true", "position")


def _pkey(k, split):
    """A group's key among the panels: the condition, or its name for a position or a sample."""
    return k if isinstance(k, str) else _gname(k, split)


def profile_group(p, green=False):
    """How the center-to-outer lines are put into plots. With green only there is one channel, so
    'all' is the same as 'channel'."""
    g = (p or {}).get("group", "channel")
    g = g if g in GROUPS else "channel"
    return "channel" if green and g == "all" else g


def profile(out_root, rows, bands=8, units="um", unit="sample", panels=None, group="channel", split=False):
    """Live and dead area in vertical bands, from the tube-center side (left) to the outer side,
    as % of each band's pixels. Built from area_profile.csv (16 bands per capture).
    split (as on 'Bars for'): one line per condition (False), per condition and position (True; its
    samples' mean), or per sample ('sample'; its positions' mean).
    group: 'channel' puts every group's live line in one plot and its dead line in another,
    'condition' gives each group a plot with its live and dead lines, 'all' puts everything in one.
    Where live and dead share a plot, dead is dashed with triangles."""
    if CTX.get("spots"):
        raise ValueError("These scans are separate places and weren't turned, so they have no center and outer side.")
    green = green_only(rows)
    group = group if group in GROUPS else "channel"
    if green and group == "all":
        group = "channel"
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
    if green:       # drawn as the first of the two channels
        b16 = b16.assign(live_px=b16["stained_px"], dead_px=0)
    fine = int(b16["band"].max()) + 1
    b16["band"] = b16["band"] * bands // fine
    per_cap = b16.groupby(["condition", "sample", "position", "folder", "file", "band"], as_index=False)[
        ["band_px", "live_px", "dead_px"]].sum()
    per_cap["live"] = 100 * per_cap["live_px"] / per_cap["band_px"]
    per_cap["dead"] = 100 * per_cap["dead_px"] / per_cap["band_px"]
    keys = ["condition", "sample"] + (["position"] if split or unit == "folder" else [])
    rep = per_cap.groupby(keys + ["band"], as_index=False)[["live", "dead"]].mean()
    width = float(rows["width_px"].median())
    scale = float(rows["um_per_px"].median()) if units == "um" else 1.0
    centers = (np.arange(bands) + 0.5) / bands * width * scale
    conds = corder(rep["condition"].unique())
    if split:       # the groups as on 'Bars for'
        groups, _, pick = _groups(rep, split)
    else:
        groups, pick = conds, (lambda df, k: df[df["condition"] == k])
    cond_of = lambda k: k if isinstance(k, str) else k[0]
    gname = lambda k: _gname(k, split)
    all_chans = ("live",) if green else ("live", "dead")
    word = {"live": "stained" if green else "live", "dead": "dead"}
    # the plots, each with its lines [(group, channel)]
    if group == "condition":
        plots_ = [(k, [(k, ch) for ch in all_chans]) for k in groups if panels is None or _pkey(k, split) in panels]
    elif group == "all":
        plots_ = [("all", [(k, ch) for k in groups for ch in all_chans])]
    else:
        plots_ = [(ch, [(k, ch) for k in groups]) for ch in all_chans if panels is None or ch in panels]
    if not plots_:
        raise ValueError("Nothing to draw.")
    both = group != "channel" and not green          # live and dead share a plot
    LK = look()
    n_p = len(plots_)
    fig, axes = _grid(n_p, panel_w(PANEL[0]), sharey=group == "condition" and n_p > 1)
    ncol = axes.shape[1]
    rows_t, varied = {}, False        # varied: markers tell apart the groups that share a plot's live and dead lines
    ux = "µm" if units == "um" else "px"
    for pi, (ax, (key, lines)) in enumerate(zip(axes.flat, plots_)):
        shapes = []
        for k, chan in lines:
            c = cond_of(k)
            i = cidx(c)
            g = pick(rep, k).groupby("band")[chan]
            mean, sd, n = g.mean().to_numpy(), g.std(ddof=1).fillna(0).to_numpy(), int(g.size().iloc[0])
            col = cond_color(c, chan)
            same = [g for g in conds if (CTX.get("parts") or {}).get(g, (g,))[0] == (CTX.get("parts") or {}).get(c, (c,))[0]]
            twin = same.index(c) if len(same) > 1 else i // len(CONDITION_COLORS)      # same colors: days, or past 4 conditions
            j = ([x for x in groups if cond_of(x) == c].index(k) if split and group != "condition"     # among its condition's groups in the plot
                 else twin if group == "all" else 0)
            if both:        # live solid with dots, dead dashed with triangles
                ls, mk = ("--", "^") if chan == "dead" else ("-", "o")
                mk = SPLIT_MARKERS[chan == "dead"][j % 6]
                varied = varied or j > 0
            elif split:     # a condition's groups share its color: line style and marker tell them apart
                ls, mk = LINESTYLES[j % len(LINESTYLES)], SPLIT_MARKERS[0][j % 6]
            else:
                ls, mk = LINESTYLES[twin % len(LINESTYLES)], "o"
            ls, mk = LK["ls"][chan] or ls, LK["mk"][chan] or mk       # as chosen under Lines
            shapes.append(mk)
            err = _err(sd, n, LK["err"])
            label = (f"{word[chan].capitalize()} (n={n})" if group == "condition" else
                     f"{gname(k)} {word[chan]} (n={n})" if both else f"{gname(k)} (n={n})")
            if LK["spread"] == "band":
                ax.fill_between(centers, np.maximum(mean - err, 0), mean + err, color=col, alpha=0.15, lw=0)
            elif LK["spread"] == "bars":
                ax.errorbar(centers, mean, yerr=err, fmt="none", color=col, capsize=4, elinewidth=ERR, capthick=ERR, zorder=2)
            ax.plot(centers, mean, ls=ls, lw=LK["lw"], color=col, label=label, zorder=2)
            for b in range(bands):
                none = mk == "none"         # still there, unseen, for the hover text
                pt = ax.scatter([centers[b]], [mean[b]], s=(60 if mk in ("^", "v", "<", ">") else 49) * LK["ms"], marker="o" if none else mk,
                                color=col, edgecolor=INK, linewidth=1, zorder=3, alpha=0 if none else 1)
                mark(pt, "dot", f"{gname(k)}, {centers[b]:.0f} {ux}\n{word[chan]} area {mean[b]:.3g} % of band\n"
                     f"{'SEM' if LK['err'] == 'sem' else 'SD'} {err[b]:.3g}, n {n}")
                row = {"area": word[chan], "condition": nm(c)}
                if split:
                    row["sample" if split == "sample" else "position"] = k[1]
                rows_t[(chan, k, b)] = {**row, "band_center": round(centers[b], 1),
                                        "n": n, "mean_pct_of_band": round(mean[b], 4), "sd": round(sd[b], 4),
                                        **({"sem": round(err[b], 4)} if LK["err"] == "sem" else {})}
        if group == "channel":
            ax.set_ylabel(L(f"{word[chan].capitalize()} area (% of band)", _panel(pi, n_p, "Y")))
        elif pi == 0:       # the y axis is shared
            ax.set_ylabel(L(f"{'Stained area' if green else 'Area'} (% of band)", "Y axis"))
        if group == "condition":
            ax.set_title(gname(key), fontsize=plt.rcParams["font.size"], loc="left")
        ax.set_xlabel(L(f"Distance from center side ({ux})", "X axis"))
        ax.set_xlim(0, width * scale)
        _yaxis(ax)
        h, lab = ax.get_legend_handles_labels()
        for hh, mk in zip(h, shapes):  # the key shows the line with its point marker
            hh.set_marker("" if mk == "none" else mk); hh.set_markeredgecolor(INK); hh.set_markeredgewidth(1)
            hh.set_markersize(plt.rcParams["lines.markersize"] * np.sqrt(LK["ms"]))
        many = 4 if group == "all" else 5          # all in one: two conditions' live and dead already crowd the panel
        if legend_at(len(h), many) == "off":
            pass
        elif legend_at(len(h), many) == "top":
            _legend_top(fig, ax, h, lab, handlelength=2.4)
        elif legend_at(len(h), many) == "side":
            _legend_side(fig, ax, h, lab, widen=pi < ncol, handlelength=2.4)   # each panel has its own; each column widens
        else:
            ax.legend(h, lab, loc="upper right", handlelength=2.4)
    if group == "condition" and n_p > 1:
        first = axes.flat[0]            # the shared y axis: from the lines of every plot, not the first one's
        first.set_autoscaley_on(True)
        first.relim()
        first.autoscale_view(scalex=False)
        _yaxis(first)
        for ax in axes.flat[1:n_p]:
            ax.tick_params(labelleft=True)        # each panel can be read on its own
    fig.tight_layout()
    order = {"live": 0, "dead": 1}               # the same table in every grouping
    table = [rows_t[k] for k in sorted(rows_t, key=lambda k: (order[k[0]], groups.index(k[1]), k[2]))]
    per = {"sample": "sample", True: "position"}.get(split, "condition")
    mean_of = ("the sample's positions" if split == "sample" else "the samples at that position" if split
               else f"{unit}s")
    std = {"live": ("-", None if split or varied else "o"), "dead": ("--", None if split or varied else "^")}
    desc = {ch: _line_words(LK["ls"][ch] or std[ch][0], LK["mk"][ch] or std[ch][1]) for ch in all_chans}
    if both:
        lines_text = f"{desc['live']}: live; {desc['dead'][0].lower() + desc['dead'][1:]}: dead. "
    else:           # the standard lines tell the conditions apart; a chosen look is said
        lines_text = "".join(f"{word[ch].capitalize()}: {_line_words(LK['ls'][ch] or '-', LK['mk'][ch]).lower()}. "
                             for ch in all_chans if LK["ls"][ch] or LK["mk"][ch])
    what = "SEM" if LK["err"] == "sem" else "SD"
    _note(fig, f"Each capture split into {bands} bands from the tube center side (left) to the outer "
          f"side (right). {'' if green else 'Dead = red pixels; live = green pixels with no red. '}"
          f"{lines_text}"
          f"{f'One line per {per}, in its condition color. ' if split else ''}"
          f"{f'One plot per {per}, on the same y axis. ' if group == 'condition' else ''}"
          f"Line: mean of {mean_of}" + {"band": f"; band: {what}.", "bars": f"; error bars: {what}.", "none": "."}[LK["spread"]])
    return fig, pd.DataFrame(table)


def scatter(out_root, rows, by="condition", folder=None, units="px", fixed=True, panels=None, split=False):
    """Horizontal position against area for every colony.
    by='condition': one panel per group, all its used captures together; split (as on 'Bars for')
    makes a group a condition (False), a condition's position (True) or a sample ('sample').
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
    split = split if by == "condition" else False
    if by != "condition":
        keys, pick = list(rows["file"]), (lambda df, k: df[df["file"] == k])
    elif split:
        keys, _, pick = _groups(cells, split)
    else:
        keys, pick = corder(cells["condition"].unique()), (lambda df, k: df[df["condition"] == k])
    keys = [k for k in keys if panels is None or _pkey(k, split) in panels]
    gname = lambda k: _gname(k, split) if by == "condition" else k
    n = len(keys)
    ncol = _cols(n)                                   # 3 or 4 beside each other, whichever leaves fewer empty places
    nrow = int(np.ceil(len(keys) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(panel_w(PANEL[0]) * ncol, size()[1] * nrow), squeeze=False,
                             sharex=True, sharey=True)
    width = float(rows["width_px"].median()) * (float(rows["um_per_px"].median()) if units == "um" else 1)
    table = []
    green = green_only(rows)
    count = lambda a, b: f"{a:,} colonies" if green else f"{a:,} green, {b:,} red"
    side = {}   # legend beside the panels: one for the whole figure
    for ax, k in zip(axes.flat, keys):
        d = pick(cells, k)
        cond = (k if isinstance(k, str) else k[0]) if by == "condition" else rows["condition"].iloc[0]
        for chan in ("live",) if green else ("live", "dead"):
            col = cond_color(cond, chan)
            e = d[d["channel"] == chan]
            ax.scatter(e["x"], e["a"], s=14, marker="o", color=col, alpha=1, linewidth=0,
                       label="Green (all stained)" if chan == "live" else "Red (dead)",
                       rasterized=True)  # points as a picture: small SVG
            table.append({"panel": gname(k), "cells": "stained" if green else chan, "n": len(e), "median_area": round(e["a"].median(), 2)
                          if len(e) else None})
        nl, nd = (d["channel"] == "live").sum(), (d["channel"] == "dead").sum()
        if by == "condition":   # each condition has its own shades, so each panel has its own key, above the box
            ax.set_title(f"{gname(k)}:{chr(10) if len(gname(k)) > 18 else ' '}{count(nl, nd)}", fontsize=12, loc="left")
            h1, _ = ax.get_legend_handles_labels()
            if legend_at() == "side":
                side.update({(f"{gname(k)} {c}" if len(keys) > 1 else c.capitalize()): hh for c, hh in zip(("green", "red"), h1)})
            else:
                ax.legend(h1, ["Green", "Red"][:len(h1)], loc="lower right", bbox_to_anchor=(1, 1.0), ncol=2, fontsize=10,
                          markerscale=1.8, handletextpad=0.1, columnspacing=0.8, borderaxespad=0.2)
        else:
            ax.set_title(f"{k}: {count(nl, nd)}", fontsize=12)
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
    elif green:     # a few large colonies hold most of the area, so on a plain axis the rest would be a flat line
        axes[0, 0].set_xlim(0, width)
        axes[0, 0].set_yscale("log")
        note = "Log area axis. "
    h, lab = axes[0, 0].get_legend_handles_labels()
    if legend_at() == "side":
        side = side or dict(zip(lab, h))
        _legend_side(fig, axes[0, -1], list(side.values()), list(side), markerscale=1.8, handletextpad=0.2)
    elif by != "condition":
        fig.legend(h, lab, loc="upper left", ncol=2, markerscale=1.8, bbox_to_anchor=(0, 1.07),
               handletextpad=0.2)
    for ax in axes.flat[max(0, len(keys) - ncol):len(keys)]:      # the lowest panel of each column
        ax.tick_params(labelbottom=True)
        ax.set_xlabel(L(f"X position{'' if CTX.get('spots') else ', center side to outer'} ({unit_x})", "X axis"))
    for ax in axes[:, 0]:
        ax.set_ylabel(L(f"Area ({unit_a})", "Y axis"))
    fig.tight_layout()
    per = {"sample": " One panel per sample, all its positions together.",
           True: " One panel per position of a condition, all its samples together."}.get(split, "")
    _note(fig, note + "Each mark is one colony from the captures used." + per)
    return fig, pd.DataFrame(table)


def rc(p):
    """Text sizes from the chosen font size (14 pt by default, as the lab style)."""
    try:
        f = min(28.0, max(6.0, float(p.get("font", 14))))
    except (TypeError, ValueError):
        f = 14.0
    return plt.rc_context({"font.size": f, "axes.labelsize": f, "axes.titlesize": f, "xtick.labelsize": max(SMALLEST, f - 2),
                           "ytick.labelsize": max(SMALLEST, f - 2), "legend.fontsize": max(SMALLEST, f - 3)})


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
            raise ValueError("Every saved folder is left out of the plots. Turn some back on under All plots.")
        raise ValueError("No folder is saved yet. Save some on step 4 first.")
    kind = p.get("kind", "compare")
    if kind == "compare":
        split = p.get("split")
        fig, t = compare(rows, p.get("measures", "area"), p.get("unit", "sample"),
                         "sample" if split == "sample" else bool(split),
                         p.get("style", "dots"), panels)
    elif kind == "days":
        fig, t = over_days(rows, p.get("measures", "area"), panels, p.get("dstyle", "lines"), p.get("value", "mean"),
                           p.get("pvalues", True) not in (False, "0", "false"))
    elif kind == "profile":
        fig, t = profile(out_root, rows, int(p.get("bands", 8)), p.get("units", "um"), p.get("unit", "sample"), panels,
                         p.get("group", "channel"), split_of(p))
    elif kind == "scatter":
        fig, t = scatter(out_root, rows, p.get("by", "condition"), p.get("folder"), p.get("units", "px"),
                         p.get("fixed", True) not in (False, "0", "false"), panels, split_of(p))
    else:
        raise ValueError(f"unknown plot {kind}")
    _title(fig)
    return fig, t, {"folders": done, "n_captures": len(rows), "hidden": CTX.get("hidden", []),
                    "cautions": CTX.get("cautions", []), "legend": CTX.get("legend", ""), "labels": list(CTX["used_labels"]), "marks": list(CTX["marks"]),
                    "colors": {c: {ch: cond_color(c, ch) for ch in ("live", "dead")} for c in CTX["all"] + CTX["lines"]},
                    "left_out": [list(x) for x in CTX["left_out"]]}


def to_svg(fig):
    b = io.StringIO()
    with plt.rc_context({"svg.hashsalt": "plot"}):          # no date and no random ids: the same plot is the same text
        fig.savefig(b, format="svg", dpi=200, metadata={"Date": None})
    plt.close(fig)
    return b.getvalue()


def file_stem(p):
    kind = p.get("kind", "compare")
    parts = {"compare": [p.get("measures", "area"), "by_" + p.get("unit", "sample"),
                         {"sample": "per_sample", True: "by_position"}.get("sample" if p.get("split") == "sample" else bool(p.get("split")), ""),
                         p.get("style", "dots")],
             "days": [p.get("measures", "area"), p.get("dstyle", "lines"), "median" if p.get("value") == "median" else ""],
             "profile": [f"{p.get('bands', 8)}_bands", p.get("units", "um"), "" if split_of(p) else "by_" + p.get("unit", "sample"),
                         {"sample": "per_sample", True: "by_position"}.get(split_of(p), ""),
                         {"condition": "per_group" if split_of(p) else "per_condition", "all": "all_in_one"}.get(profile_group(p), "")],
             "scatter": [p.get("by", "condition"), p.get("folder", "") if p.get("by") == "capture" else "",
                         {"sample": "per_sample", True: "by_position"}.get(split_of(p), "") if p.get("by", "condition") == "condition" else "",
                         p.get("units", "px")]}[kind]
    return "_".join([kind] + [x for x in parts if x])


_cache = {}


def signature(out_root):
    """Changes whenever a folder finishes processing again."""
    return tuple(sorted((ri, os.path.getmtime(ri)) for ri in core.matching(out_root, "*", "run_info.json")))


def render(out_root, p, only=None, fig_settings=None):
    """SVG, table and info for the plot, cached until the options, figure settings or the finished
    folders change."""
    key = (out_root, json.dumps(p, sort_keys=True), json.dumps(fig_settings or {}, sort_keys=True),
           signature(out_root), json.dumps(_choices(out_root), sort_keys=True), tuple(sorted(only)) if only is not None else None)
    if key not in _cache:
        with _lock, rc(p):
            fig, t, info = make(out_root, p, only, fig_settings=fig_settings)
            svg = to_svg(fig)
            # the same numbers, options and figure settings give the same drawing
            _cache[key] = (svg, t, {**info, "drawing": hashlib.sha1(svg.encode()).hexdigest()[:12]})
        while len(_cache) > 40:
            _cache.pop(next(iter(_cache)))
    return _cache[key]


PANEL_NAMES = {"stained_density_pct": "Stained area", "live_density_pct": "Live area", "dead_density_pct": "Dead area", "dead_fraction_pct": "Dead share",
               "green_count": "Green colonies", "red_count": "Red colonies", "live": "Live", "dead": "Dead"}


def clean_name(name):
    """A file name people can read: no path characters, no leading dot, at most 120 characters."""
    bad = '/\\:*?"<>|'
    n = "".join("-" if ch in bad or ord(ch) < 32 else ch for ch in str(name or "")).strip().lstrip(".").strip()
    return " ".join(n.split())[:120]


def panel_ids(out_root, p, only=None, fig_settings=None):
    """The panels of a plot, each of which can be saved on its own: [(name for the file, panel key)]."""
    kind = p.get("kind", "compare")
    _start(p, fig_settings, file_stem(p))
    rows, _ = load(out_root, only)
    if kind in ("compare", "days"):
        if kind == "compare" and p.get("style") == "paired":
            return []
        return [(PANEL_NAMES[m], m) for m in sets(rows)[p.get("measures", "area")]]
    if kind == "profile":
        g, split = profile_group(p, green_only(rows)), split_of(p)
        if g == "condition":
            keys = _groups(rows, split)[0] if split else corder(rows["condition"].unique())
            return [(clean_name(_gname(k, split)), _pkey(k, split)) for k in keys]
        if g == "all":
            return []
        return [("Stained", "live")] if green_only(rows) else [("Live", "live"), ("Dead", "dead")]
    if p.get("by", "condition") == "capture":
        keys = list(rows[rows["folder"] == p.get("folder")]["file"])
    elif split_of(p):
        return [(clean_name(_gname(k, split_of(p))), _pkey(k, split_of(p))) for k in _groups(rows, split_of(p))[0]]
    else:
        keys = corder(rows["condition"].unique())
    return [(clean_name(nm(k) if p.get("by", "condition") != "capture" else k), k) for k in keys]


EXPORTS = (".png", ".svg", ".pdf")
META = ".cellpipe"   # in plots/: what each saved plot is (options, figure settings, drawing), so the app knows it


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
            "figure": fig_settings or {}, "drawing": render(out_root, p, only, fig_settings)[2]["drawing"], "formats": [e[1:] for e in formats],
            "panels": len(ids) > 1, "files": [os.path.relpath(x, d).replace(os.sep, "/") for x in out],
            **{k: v for k, v in info.items() if k in ("folders", "n_captures", "hidden", "left_out")}}
    with open(os.path.join(d, META, name + ".json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2)
    return [os.path.relpath(x, out_root).replace(os.sep, "/") for x in out]       # / on every system, as the page uses them


def saved_list(out_root):
    """Saved plots, newest first. Plots saved before names were chosen (a <stem>.json with the
    options next to the images) are listed too, marked old."""
    d = os.path.join(out_root, "plots")
    out = []
    for m in core.matching(d, META, "*.json"):
        try:
            e = json.load(open(m))
        except (OSError, ValueError):
            continue
        e["files"] = [f for f in e.get("files", []) if os.path.exists(os.path.join(d, f))]
        if e["files"]:
            out.append(e)
    for m in core.matching(d, "*.json"):
        try:
            e = json.load(open(m))
        except (OSError, ValueError):
            continue
        if "options" not in e:
            continue
        stem = os.path.splitext(os.path.basename(m))[0]
        files = sorted(f for f in (os.path.basename(x) for x in core.matching(d, glob.escape(stem) + "*"))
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
    """The saved plot of that name. Capitals don't matter: on most disks "alpha" and "Alpha" are the same file."""
    found = [e for e in saved_list(out_root) if e["name"].casefold() == str(name).casefold()]
    return next((e for e in found if e["name"] == name), found[0] if found else None)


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


def saved_state(out_root, p, fig_settings, table, drawing):
    """Is the plot on screen saved? The newest saved plot with the same options: 'saved' if it looks
    the same, else 'changed'. Processing or saving folders again doesn't matter as long as the plot
    stays the same. Plots saved before the drawing was noted are compared by their numbers."""
    def same_numbers(e):
        try:
            with open(os.path.join(out_root, "plots", e["name"] + ".csv"), encoding="utf-8", newline="") as fh:
                return fh.read().replace("\r\n", "\n") == table.to_csv(index=False, lineterminator="\n")
        except (OSError, UnicodeDecodeError):
            return False

    def settings(f):
        return json.dumps(f or {}, sort_keys=True)
    key = json.dumps(p, sort_keys=True)
    for e in saved_list(out_root):
        if json.dumps(e.get("options"), sort_keys=True) == key:
            same = e.get("old") or (e["drawing"] == drawing if e.get("drawing") else
                                    settings(e.get("figure")) == settings(fig_settings) and same_numbers(e))
            return {"name": e["name"], "saved": e["saved"], "state": "saved" if same else "changed", "old": bool(e.get("old"))}
    return None
