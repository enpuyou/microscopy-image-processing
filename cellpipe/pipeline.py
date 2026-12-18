"""Process one scan folder (e.g. A3_P1) into a complete, self-contained output folder.

Used by both the command line (process.py) and the web app (app.py).

Output, in <dest>/:
    images/<name>_composite.png   green + red together, oriented, fixed brightness/contrast
    images/<name>_green.png, _red.png  green (FITC, live) and red (TRITC, dead) channels
    images/<name>_brightfield.png brightfield, oriented
    images/<name>_outlines.png    green + red with counted particles outlined
                                  (white = green channel, magenta = red channel)
                                  (small copies for the web app are kept in the app's cache, see thumbs.py)
    images/SUM_<stack>_composite.png, SUM_<stack>_composite_brightfield.png, raw_oriented/SUM_<stack>.tif
                                  z-stacks with their slices added up (see zstack.py)
    raw_oriented/<name>.tif       oriented raw 16-bit channels (FITC, TRITC, TD), for re-checking in Fiji
    particles/<name>_green.csv, _red.csv   one row per particle: Area, X, Y, Circ., AR, Round, Solidity (pixels)
    summary.csv                   one row per capture: layout, colony counts, live/dead area, quality checks
    area_profile.csv              live and dead pixels in 16 bands from the tube-center side to the outer side
    warnings.txt                  layout and quality problems (empty if none)
    run_info.json                 settings, versions, input files; written last, so its presence
                                  means the folder finished
Results from before 1.6 have the older names (<name>.png, _C1, _C2, _TD, and SUM_<stack>.png, SUM_<stack>_composite.png
for the sum over brightfield) and no "file_names" in run_info.json. They are read through core.result_file, and a
working copy made of them is renamed (rename_old).
"""
import copy
import filecmp
import hashlib
import json
import os
import re
import shutil
import time
import platform
from datetime import datetime
from importlib import metadata

import numpy as np
import pandas as pd
import tifffile
from PIL import Image
from scipy import ndimage

from . import brightness, colonies, core, particles_py, survey, updates, zstack

PIPELINE_VERSION = "1.1"   # 1.1: live/dead by area, red = dead, green without red = live
PROFILE_BANDS = 16

DEFAULTS = {
    "engine": "python",            # python | imagej (identical results; imagej needs Java 21)
    "min_size": 1,                 # smallest particle in pixels (1 keeps every particle, as the old Fiji script did)
    "threshold_on": "display",     # 8-bit image after the display range (as the old Fiji macro did), or the raw 12-bit channel
    "threshold": "auto",           # image (picked for every image, as Fiji does; also auto), or fixed (a level set by
                                   # the user, count_from)
    "count_from": {"FITC": 20, "TRITC": 20},   # fixed: % of the way from black to full, above which a pixel counts
    "display": {"FITC": [500, 3600], "TRITC": [1000, 3100]},
    "qc": {
        "saturated_pct": 0.5,      # flag if more than this % of a channel's pixels are at the maximum
        "focus_ratio": 0.5,        # flag if brightfield sharpness < this x the folder median
    },
}

# What the files are and what to do with them (cellpipe/survey.py). Set on step 1, not on the settings page.
SETUP = {
    "layout": "auto",              # auto | tube (4 scans around each cut, turned) | spots (separate places, not turned)
    "names": {},                   # corrections to how folder names are read: {"D": "day", …}
    "ignore": {},                  # files left out by the user: {folder: [names]}
    "scans": {},                   # scans turned or used by hand on step 2: {folder: {name: {"size": bytes, "turn": degrees, "use": true}}}
    "labels": {},                  # condition, sample, day, position typed in on step 1: {folder: {"sample": "3"}}
    "fine": {},                    # findings the user marked as fine: {folder or "": [ids]}
    "range_set": False,            # scans without red: the brightness range was chosen (cellpipe/brightness.py)
}

THUMB = 480


def settings_with_defaults(s=None):
    out = json.loads(json.dumps({**DEFAULTS, **SETUP}))
    for k, v in (s or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k].update(v)
        else:
            out[k] = v
    if out["threshold"] == "fixed" and "count_from" not in (s or {}):
        out["count_from"] = {"FITC": 0, "TRITC": 0}     # from before the level could be set: everything above black
    return out


def _turned_otherwise(src, info, S, dest, name):
    """Were scans used or turned in another way than now? By hand since, or because which scans are retakes
    and which make up a cut has been worked out better."""
    try:
        t = pd.read_csv(os.path.join(dest, "summary.csv"))
        ori = check_layout(src, info["settings"].get("layout", "tube"), S["ignore"].get(name, []), S["scans"].get(name))[0]
        return any(r.file in ori and (bool(r.use), int(r.rotation_ccw_deg)) != (ori[r.file]["use"], ori[r.file]["rot"]) for r in t.itertuples())
    except (OSError, ValueError, KeyError, AttributeError):
        return False


def counted_by(settings, red=True):
    """How a folder was counted, in words."""
    S = settings_with_defaults(settings)
    if S["threshold"] != "fixed":
        return "Fiji's method"
    g, r = S["count_from"]["FITC"], S["count_from"]["TRITC"]
    if not red or g == r:
        return f"From {g:g}% of full" if g else "Everything above black"
    return f"From {g:g}% of full green and {r:g}% of full red"


LEVELS = 4          # how far down scans are looked for
MOST = 5000         # folders looked through at most, so choosing a whole drive ends


def _folders_with_scans(root):
    """Every folder in and under root with .nd2 files in it, by name only (fast, also for a whole drive).
    Processed folders are passed over."""
    found, todo, seen = [], [(root, 0)], 0
    while todo and seen < MOST:
        d, level = todo.pop(0)
        seen += 1
        survey.check()
        try:
            with os.scandir(d) as it:
                entries = [e for e in it if not e.name.startswith(".")]
            if any(e.name.lower().endswith(".nd2") for e in entries):
                found.append(d)
            elif any(e.name == "run_info.json" for e in entries):
                continue        # a processed folder: there are no scans in it
            if level < LEVELS:
                todo += [(e.path, level + 1) for e in sorted(entries, key=lambda e: core.natural_key(e.name + ".")) if e.is_dir()]
        except OSError:
            if d == root:
                raise       # nothing is known then: not the same as finding no scans
            continue
    return found


def find_scan_folders(root, away=None):
    """{name: path} of all scan folders in and under root: the ones with single images in them. A folder
    further down is named after the way to it (EZ_D50/P1 is EZ_D50_P1), so two of them can't be mixed up.
    away: filled with how many scans are offloaded (survey.offloaded()). If some of them were never read, nothing is
    looked at, because that would download them, and the answer is {}."""
    root = root.rstrip("/") or root
    survey.doing("look")
    ds = _folders_with_scans(root)
    if away is not None:
        away.update(survey.offloaded(ds))
        if away["unknown"]:
            return {}
    survey.read_ahead(ds)
    survey.doing("check")
    ds = [d for d in ds if core.find_captures(d)]
    out = {}
    for d in ds:
        way = os.path.relpath(d, os.path.dirname(root) if root in ds else root).split(os.sep)
        name = first = "_".join(way)
        n = 1
        while name in out:
            n, name = n + 1, f"{first}_{n + 1}"
        out[name] = d
    return dict(sorted(out.items(), key=lambda x: core.natural_key(x[0] + ".")))


def places(root):
    """Where the scan folders under root are, when that is in more than one place: ([(folder, number of
    scan folders)], names of folders with only z-stacks or overviews). A scan folder with others inside it
    counts as one place with them. Looks at no more than is needed to tell if a folder has single images."""
    root = root.rstrip("/") or root
    survey.doing("look")
    ds = _folders_with_scans(root)
    good = dict(zip(ds, survey.side_by_side(lambda d: any(survey.is_capture(p) or survey.read(p)["kind"] == "away" for p in core.matching(d, "*.nd2")), ds, "check")))
    full = [d for d in ds if good[d]]
    inside = {d: next((p for p in full if d.startswith(p + os.sep) and p != root), None) for d in full}
    holds = {p for p in inside.values() if p}
    count = {}
    for d in full:
        p = inside[d] or (d if d in holds or d == root else os.path.dirname(d))
        count[p] = count.get(p, 0) + 1
    return sorted(count.items(), key=lambda x: core.natural_key(os.path.relpath(x[0], root) + ".")), [d for d in ds if not good[d]]


def same_files(a, b):
    """Two input signatures describe the same scans: same file names, sizes and times they were taken. All
    single images of a microscope have the same size, so without the time a scan replaced by another one
    isn't noticed (signatures from before version 1.4 don't have it). Modification times are kept in the
    signature but not compared, because copying scans often resets them while the files are the same."""
    a, b = a or [], b or []
    return [list(x[:2]) for x in a] == [list(x[:2]) for x in b] and \
        all(x[3] == y[3] for x, y in zip(a, b) if len(x) > 3 and len(y) > 3 and x[3] and y[3])


def taken(path):
    """When a scan was taken, as text. None if the file doesn't say."""
    w = survey.read(path).get("when")
    return w.isoformat() if w else None


def same_scan(c, path):
    """Is a choice made by hand about this file, and not about an earlier one with its name?"""
    return c.get("size") in (None, os.path.getsize(path)) and c.get("taken") in (None, taken(path))


def scans_state(root):
    """Short text that changes when a scan in or under root is added, removed or replaced."""
    out = []
    for d in _folders_with_scans(root):
        try:
            with os.scandir(d) as it:
                for e in it:
                    if e.name.lower().endswith(".nd2") and not e.name.startswith("."):
                        st = e.stat()
                        out.append((d, e.name, st.st_size, st.st_mtime_ns))
        except OSError:
            continue
    return hashlib.sha1(json.dumps(sorted(out)).encode()).hexdigest()[:12]


def inputs_signature(folder, ignore=()):
    """Name, size, modification time and time of taking of the input files (to detect changed inputs)."""
    sig = []
    for p in core.find_captures(folder, ignore):
        st = os.stat(p)
        sig.append([os.path.basename(p), st.st_size, int(st.st_mtime), taken(p)])
    return sig


_layouts = {}       # what it depends on -> check_layout(): asked for often, and the same until a file or a choice changes


def check_layout(folder, layout="tube", ignore=(), chosen=None):
    """Fast layout check from metadata only. Returns (orientation info, warnings, n captures).
    chosen: what the user decided on step 2, {name: {"size", "taken", "turn", "use"}}. It holds for that file only,
    not for another one that has the name later."""
    files = {os.path.splitext(os.path.basename(p))[0]: p for p in core.find_captures(folder)}
    chosen = {n: c for n, c in (chosen or {}).items() if n in files and same_scan(c, files[n])}
    key = (folder, layout, json.dumps([sorted(ignore), chosen, [(n, os.path.getsize(p), os.stat(p).st_mtime_ns) for n, p in files.items()]], sort_keys=True))
    if key not in _layouts:
        if len(_layouts) > 2000:
            _layouts.clear()
        _layouts[key] = _check_layout(files, layout, set(ignore), chosen)
    return copy.deepcopy(_layouts[key])


def _check_layout(files, layout, ignore, chosen):
    broken = [f"{n} can't be read" for n, p in files.items() if n not in ignore and survey.read(p)["kind"] == "unreadable"]
    ims = {n: m for n, m in ((n, survey.read(p)) for n, p in files.items()) if m["kind"] != "unreadable"}
    here = {n: m for n, m in ims.items() if n not in ignore}
    if not here:
        return {}, broken or ["no captures"], 0
    rule = core.spots if layout == "spots" else core.orientations
    ori, warnings = rule(*survey.places(here))
    if len(here) < len(ims) and any(not w.startswith("retakes") for w in warnings):
        # a scan that was left out is missing in its cut: that is known, so it is no problem
        full, said = rule(*survey.places(ims))
        out = {n for n in ims if n not in here}
        if not any(o["retake_of"] in out for n, o in full.items() if n in here):
            said = [w for w in said if not any(re.search(rf"(?<!\w){re.escape(n)}(?! ?\w)", w) for n in out)]
            if len(said) < len(warnings):
                ori, warnings = {n: full[n] for n in ims if n in here}, said
    warnings = core.by_hand(ori, warnings, chosen)
    return ori, broken + warnings, len(here)


def capture_positions(folder, ignore=()):
    """{capture: (stage x, stage y)} in um."""
    ims = {os.path.splitext(os.path.basename(p))[0]: survey.read(p) for p in core.find_captures(folder, ignore)}
    return {n: (m["x"], m["y"]) for n, m in ims.items() if m["kind"] != "unreadable"}


def _versions(engine):
    v = {"app": updates.VERSION, "pipeline": PIPELINE_VERSION, "python": platform.python_version()}
    for pkg in ("nd2", "numpy", "scipy", "pandas", "opencv-python-headless"):
        try:
            v[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            pass
    if engine == "imagej":
        try:
            import scyjava
            v["imagej"] = str(scyjava.jimport("ij.IJ").getFullVersion())
        except Exception:
            v["imagej"] = "unknown"
    return v


def _outline(mask):
    return mask & ~ndimage.binary_erosion(mask, structure=np.ones((3, 3), bool), border_value=0)


def _focus(td):
    """Brightfield sharpness: variance of the Laplacian, scaled by brightness (higher = sharper)."""
    a = td.astype(float)
    m = a.mean() or 1.0
    return float(ndimage.laplace(a / m).var())


def _size_bins(df, prefix):
    a = df["Area"].to_numpy() if len(df) else np.array([])
    return {f"{prefix}_n_1px": int((a == 1).sum()), f"{prefix}_n_2_4px": int(((a >= 2) & (a <= 4)).sum()),
            f"{prefix}_n_5_9px": int(((a >= 5) & (a <= 9)).sum()), f"{prefix}_n_10px_plus": int((a >= 10).sum())}


def render_capture(rot, n, use, ranges, S, dest, ij=None):
    """Everything that depends on the display ranges, for one turned capture: the display images,
    thresholds, particles, live/dead area and the band profile. Writes the files and returns
    (summary fields, band rows). ranges: {"FITC": [lo, hi], "TRITC": [lo, hi]}. Without a red
    channel there is no live and dead, only stained area. With a level set by the user, a pixel counts
    when it is brighter than that share of the range: the experiment's range, or the capture's own if
    it was adjusted."""
    chans = {c: k for c, k in core.CHANNELS.items() if k in rot}
    fixed = S["threshold"] == "fixed"
    img = os.path.join(dest, "images")
    g8 = core.display8(rot["FITC"], "FITC", ranges)
    zero = np.zeros_like(g8)
    r8 = core.display8(rot["TRITC"], "TRITC", ranges) if "TRITC" in rot else zero
    comp = core.composite(g8, r8)
    Image.fromarray(comp).save(os.path.join(img, f"{n}_composite.png"))
    Image.fromarray(np.dstack([zero, g8, zero])).save(os.path.join(img, f"{n}_green.png"))
    if "C2" in chans:
        Image.fromarray(np.dstack([r8, zero, zero])).save(os.path.join(img, f"{n}_red.png"))
    tot = comp.shape[0] * comp.shape[1]
    row = {}
    for cname, chan in chans.items():
        color = "green" if cname == "C1" else "red"
        row[f"{color}_display_lo"], row[f"{color}_display_hi"] = ranges[chan]
    row["display_adjusted"] = any(list(ranges[c]) != list(S["display"][c]) for c in chans.values())
    overlay = comp.copy()
    masks = {}
    for cname, chan in chans.items():
        color = "green" if cname == "C1" else "red"
        if fixed:   # as black and white, so the rest (and Fiji) finds exactly these pixels
            cutoff = brightness.cutoff(ranges[chan], S["count_from"][chan])
            source = np.where(rot[chan] > cutoff, 255, 0).astype(np.uint8)
        else:
            source = rot[chan] if S["threshold_on"] == "raw" else (g8 if chan == "FITC" else r8)
        row[f"{color}_background_top"] = round(brightness.background(rot[chan]))
        label = f"{n}_{cname}"
        if S["engine"] == "imagej" and source.min() < source.max():   # one value everywhere: nothing to count
            df, thr = ij.run(source, label, min_size=S["min_size"])
        else:
            df, thr = particles_py.run(source, label, min_size=S["min_size"])
        df.to_csv(os.path.join(dest, "particles", f"{n}_{color}.csv"), index=False)
        mask = source > 0 if fixed else particles_py.threshold_mask(source)[0]
        if S["min_size"] > 0:
            lab, k = ndimage.label(mask, structure=np.ones((3, 3), bool))
            sizes = np.bincount(lab.ravel())
            mask = (sizes >= S["min_size"])[lab] & mask
        masks[color] = mask
        overlay[_outline(mask)] = (255, 255, 255) if cname == "C1" else (255, 0, 255)
        row[f"{color}_count"] = len(df)
        row[f"{color}_area_px"] = int(df["Area"].sum()) if len(df) else 0
        if fixed:
            row[f"{color}_threshold"] = cutoff
        elif np.isnan(thr):
            row[f"{color}_threshold"] = np.nan
            if S["threshold_on"] != "raw":
                row[f"{color}_threshold_8bit"] = np.nan
        elif S["threshold_on"] == "raw":
            row[f"{color}_threshold"] = round(thr, 1)
        else:  # 8-bit level -> lowest raw value that reaches it, so it reads on the same 0-4095 scale
            lo, hi = ranges[chan]
            row[f"{color}_threshold_8bit"] = int(thr)
            row[f"{color}_threshold"] = round(lo + thr * (hi - lo) / 255, 1)
        row.update(_size_bins(df, color))
    Image.fromarray(overlay).save(os.path.join(img, f"{n}_outlines.png"))

    # Live/dead by area, one label per pixel. Green is a counterstain and red marks dead cells,
    # so a red pixel is dead (with or without green) and a green pixel with no red is live.
    # A colony can be part live, part dead.
    edges = np.linspace(0, tot // comp.shape[0], PROFILE_BANDS + 1).astype(int)
    if "red" not in masks:
        stained = masks["green"]
        row.update(stained_px=int(stained.sum()), total_pixels=tot, stained_density_pct=round(100 * float(stained.mean()), 4))
        return row, [dict(file=n, use=use, band=b, x0_px=int(edges[b]), x1_px=int(edges[b + 1]),
                          band_px=int(stained[:, edges[b]:edges[b + 1]].size),
                          stained_px=int(stained[:, edges[b]:edges[b + 1]].sum())) for b in range(PROFILE_BANDS)]
    red_px, green_px, yellow_px = core.count_rgy_pixels(comp)
    dead = masks["red"]
    live = masks["green"] & ~dead
    n_live, n_dead = int(live.sum()), int(dead.sum())
    row.update(live_px=n_live, dead_px=n_dead, total_pixels=tot,
               live_density_pct=round(100 * n_live / tot, 4), dead_density_pct=round(100 * n_dead / tot, 4),
               dead_fraction_pct=round(100 * n_dead / (n_live + n_dead), 3) if n_live + n_dead else np.nan,
               # the old notebook's composite colour count, kept for comparison only
               composite_green_px=green_px, composite_red_px=red_px, composite_yellow_px=yellow_px,
               composite_live_pct=round(100 * green_px / tot, 6),
               composite_dead_pct=round(100 * (red_px + yellow_px) / tot, 6))
    # live and dead pixels in vertical bands from the tube-center side (left) to the outer side
    bands = []
    for b in range(PROFILE_BANDS):
        sl = slice(edges[b], edges[b + 1])
        bands.append(dict(file=n, use=use, band=b, x0_px=int(edges[b]), x1_px=int(edges[b + 1]),
                          band_px=int(live[:, sl].size), live_px=int(live[:, sl].sum()),
                          dead_px=int(dead[:, sl].sum())))
    return row, bands


def _qc(summary, S):
    """qc_flags for every row (sharpness is relative to the folder, so all rows at once)."""
    q = S["qc"]
    med_focus = summary["focus"].median()
    out = []
    for _, r in summary.iterrows():
        f = []
        for color in ("green", "red"):
            if pd.isna(r.get(f"{color}_count")):
                continue            # not recorded
            top = r.get(f"{color}_background_top")      # not recorded before December 2026 with Fiji's method
            if pd.notna(top) and pd.notna(r[f"{color}_threshold"]) and top > r[f"{color}_threshold"]:
                f.append(f"{color} background (up to {top:.0f}) is brighter than the cutoff ({r[f'{color}_threshold']:.0f}), so noise counts too")
            if S["threshold"] == "fixed":       # saturated pixels are above the cutoff either way
                if r[f"{color}_count"] == 0:
                    f.append("nothing stained here, counts as 0" if "red_count" not in r or pd.isna(r["red_count"]) else f"no {color} particles found")
                continue
            if r[f"{color}_saturated_pct"] > q["saturated_pct"]:
                f.append(f"{r[f'{color}_saturated_pct']:.1f}% of {color} pixels saturated")
            if pd.isna(r[f"{color}_threshold"]):
                f.append(f"no {color} signal above the brightness range, so nothing was counted")
            elif r[f"{color}_count"] == 0:
                f.append(f"no {color} particles found")
        if med_focus and r["focus"] < q["focus_ratio"] * med_focus:
            f.append(f"brightfield less sharp than the rest ({r['focus'] / med_focus:.0%} of the folder median)")
        out.append("; ".join(f))
    return out


def _write_tables(dest, summary, bands, layout_warnings, S):
    """summary.csv (with qc_flags), area_profile.csv and warnings.txt. Returns all warnings."""
    summary = summary.drop(columns=["qc_flags"], errors="ignore")
    summary.insert(summary.columns.get_loc("layout_flags") + 1, "qc_flags", _qc(summary, S))
    summary.to_csv(os.path.join(dest, "summary.csv"), index=False)
    pd.DataFrame(bands).to_csv(os.path.join(dest, "area_profile.csv"), index=False)
    warnings = list(layout_warnings) + [f"{r.file}: {r.qc_flags}" for r in summary.itertuples() if r.qc_flags]
    with open(os.path.join(dest, "warnings.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(warnings) + ("\n" if warnings else ""))
    return summary, warnings


def _write_info(dest, info):
    ri = os.path.join(dest, "run_info.json")
    with open(ri + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(info, fh, indent=2)
    os.replace(ri + ".tmp", ri)


def adjust_capture(dest, file, ranges, settings, ij=None, how=None):
    """Redo one processed capture with new display ranges (None = the experiment's), from its
    turned raw TIFF. Updates the images, particles, summary.csv, area_profile.csv and run_info.
    how: what else to record with this capture's range in run_info's "adjusted" (a suggestion accepted,
    see cellpipe/learn.py); without it the range counts as set by hand."""
    S = settings_with_defaults(settings)
    info = json.load(open(os.path.join(dest, "run_info.json")))
    ranges = {**S["display"], **(ranges or {})}
    arr = tifffile.imread(os.path.join(dest, "raw_oriented", f"{file}.tif"))
    summary = pd.read_csv(os.path.join(dest, "summary.csv"))
    S["threshold"] = info["settings"].get("threshold", "image")
    S["count_from"] = settings_with_defaults(info["settings"])["count_from"]
    bands = pd.read_csv(os.path.join(dest, "area_profile.csv"))
    i = summary.index[summary["file"] == file]
    if not len(i):
        raise ValueError(f"{file} is not in this folder")
    i = i[0]
    rot = {"FITC": arr[0]}
    if pd.notna(summary.iloc[i].get("red_count")):
        rot["TRITC"] = arr[1]
    _fill_ranges(summary, S)
    fields, b = render_capture(rot, file, bool(summary.at[i, "use"]), ranges, S, dest, ij)
    for k, v in fields.items():
        if k not in summary.columns:
            summary[k] = np.nan
        summary[k] = summary[k].astype(object)
        summary.at[i, k] = v
    bands = pd.concat([bands[bands["file"] != file], pd.DataFrame(b)], ignore_index=True)
    order = {f: k for k, f in enumerate(summary["file"])}
    bands = bands.sort_values(["file", "band"], key=lambda c: c.map(order) if c.name == "file" else c)
    summary, warnings = _write_tables(dest, summary, bands, info.get("layout_warnings", []), S)
    info.update(edited=datetime.now().isoformat(timespec="seconds"), edits=info.get("edits", 0) + 1, warnings=warnings,
                adjusted=_with_how(_adjusted(summary), info.get("adjusted") or {}, file, how), own_cutoffs=_own_cutoffs(summary, S))
    _write_info(dest, info)
    return summary[summary["file"] == file].iloc[0].to_dict()


def _fill_ranges(summary, S):
    """Folders processed before per-capture ranges existed have no range columns: they used the
    experiment's display ranges, so fill those in (in place)."""
    cols = {"green_display_lo": S["display"]["FITC"][0], "green_display_hi": S["display"]["FITC"][1],
            "red_display_lo": S["display"]["TRITC"][0], "red_display_hi": S["display"]["TRITC"][1],
            "display_adjusted": False}
    for k, v in cols.items():
        if k.startswith("red") and "red_count" not in summary.columns:
            continue
        if k not in summary.columns:
            summary[k] = v
        summary[k] = summary[k].astype(object).where(summary[k].notna(), v)


def _own_cutoffs(summary, S):
    """With a level set by the user: was every adjusted capture counted with its own? (Until December 2026 an
    adjustment only changed how the image looked.)"""
    a = summary[summary["display_adjusted"].astype(str) == "True"]
    return all(abs(r["green_threshold"] - brightness.cutoff((r["green_display_lo"], r["green_display_hi"]), S["count_from"]["FITC"])) < 0.2
               for _, r in a.iterrows())


def ranges_only(entry):
    """The display ranges of an entry of "adjusted", without what else was recorded with them."""
    return {c: v for c, v in (entry or {}).items() if c in core.CHANNELS.values()}


def _with_how(now, was, file, how):
    """The adjusted ranges, with what was recorded with them before (when the range stayed the same) and how
    this file's range was set now."""
    out = {}
    for k, r in now.items():
        extra = how if k == file else {x: v for x, v in (was.get(k) or {}).items() if x not in r} \
            if ranges_only(was.get(k)) == r else None
        out[k] = {**r, **(extra or {})}
    return out


def _adjusted(summary):
    def ranges(r):
        return {c: [int(r[f"{color}_display_lo"]), int(r[f"{color}_display_hi"])] for c, color in (("FITC", "green"), ("TRITC", "red"))
                if pd.notna(r.get(f"{color}_count"))}
    return {r["file"]: ranges(r) for _, r in summary.iterrows() if str(r["display_adjusted"]) == "True"}


def copy_results(src, dest):
    """Copy a processed folder. The turned raw TIFFs never change after processing, so they are
    hard-linked (no extra disk space) where the disk allows it."""
    def link_or_copy(a, b):
        if os.sep + "raw_oriented" + os.sep in a:
            try:
                return os.link(a, b)
            except OSError:
                pass
        return shutil.copy2(a, b)
    shutil.copytree(src, dest, copy_function=link_or_copy, ignore=lambda d, names: [n for n in names if n == ".DS_Store" or n == "thumbs" and os.path.basename(d) == "images"])
    rename_old(dest)


def same_contents(a, b):
    """Do two folders hold the same files with the same bytes? (.DS_Store is ignored.)"""
    fa = files_in(a)
    return fa == files_in(b) and all(
        os.path.samefile(os.path.join(a, f), os.path.join(b, f)) or
        filecmp.cmp(os.path.join(a, f), os.path.join(b, f), shallow=False) for f in fa)


THUMBS = "images/thumbs/"     # small copies that results from before 1.6 hold; the app keeps them in its cache now


def slashed(f):
    """A path inside a results folder as it is stored in run_info.json: with / on every system, so a folder saved on a
    Mac and saved again on Windows (or the reverse) still knows its own files. Lists written on Windows before 1.11
    hold \\ and are read with / too."""
    return str(f).replace("\\", "/")


def files_in(d):
    """The files of a results folder, with / between folders on every system, without .DS_Store and the small copies of
    older results."""
    return {p for p in (slashed(os.path.relpath(os.path.join(r, f), d)) for r, _, fs in os.walk(d) for f in fs if f != ".DS_Store")
            if not p.startswith(THUMBS)}


# What the app writes for one image or z-stack sum, by folder, with the names before 1.6 too. For results saved before
# the files were listed in run_info.json.
OWN_FILES = {"": ("summary.csv", "area_profile.csv", "run_info.json", "warnings.txt"),
             "images": ("_composite.png", "_green.png", "_red.png", "_brightfield.png", "_outlines.png", "_composite_brightfield.png",
                        ".png", "_C1.png", "_C2.png", "_TD.png"),
             "images/thumbs": (".jpg", "_TD.jpg", "_outlines.jpg"),
             "raw_oriented": (".tif",), "particles": ("_green.csv", "_red.csv", "_C1.csv", "_C2.csv")}


def result_names(d):
    """The images and z-stack sums of a results folder, from summary.csv and run_info.json."""
    info = core.read_json(os.path.join(d, "run_info.json")) or {}
    names = {z["file"] for z in info.get("zstacks") or [] if z.get("file")}
    try:
        names |= set(pd.read_csv(os.path.join(d, "summary.csv"), usecols=["file"], dtype=str)["file"])
    except (OSError, ValueError):
        pass
    return names


def rename_old(d):
    """Give the files of a working copy from before 1.6 their names now, and mark it so in run_info.json. Only the app's
    own files are renamed. In two rounds, because a z-stack sum's old SUM_x.png becomes SUM_x_composite.png, which was
    the name of the old sum over brightfield. Returns how many."""
    info = core.read_json(os.path.join(d, "run_info.json"))
    if not isinstance(info, dict) or info.get("file_names", 1) >= core.FILE_NAMES:
        return 0
    names, moves = result_names(d), []
    for sub in core.RENAMED:
        try:
            files = os.listdir(os.path.join(d, sub))
        except OSError:
            continue
        moves += [(os.path.join(d, sub, f), new) for f in files if (new := core.new_name(os.path.join(d, sub, f), names))]
    for old, new in moves:
        os.replace(old, new + ".renaming")
    for old, new in moves:
        os.replace(new + ".renaming", new)
    info["file_names"] = core.FILE_NAMES
    if "files" in info:         # listed at its save
        renamed = {slashed(os.path.relpath(o, d)): slashed(os.path.relpath(n, d)) for o, n in moves}
        info["files"] = sorted(renamed.get(slashed(f), slashed(f)) for f in info["files"])
    _write_info(d, info)
    return len(moves)


def added_files(saved):
    """Files in a saved folder that someone else put there, not the app. When in doubt a file counts as added."""
    with open(os.path.join(saved, "run_info.json"), encoding="utf-8") as fh:
        info = json.load(fh)
    if "files" in info:
        return files_in(saved) - {slashed(f) for f in info["files"]}
    names = {os.path.splitext(os.path.basename(f[0] if isinstance(f, list) else f))[0] for f in info.get("inputs") or []}
    stacks = {z["file"] for z in info.get("zstacks") or [] if z.get("file")}
    try:
        names |= set(pd.read_csv(os.path.join(saved, "summary.csv"), usecols=["file"], dtype=str)["file"])
    except (OSError, ValueError):
        pass
    own = set(OWN_FILES[""]) | {f"{d}/{n}{end}" for d, ends in OWN_FILES.items() if d for n in names | stacks for end in ends}
    return {f for f in files_in(saved) - own if not (f.startswith("colonies/") and any(os.path.basename(f).startswith(s) for s in stacks))}


def _link_or_copy(a, b):
    """The same file in a second place without copying it, where the disk allows (not exFAT, some network
    or cloud drives): then it is copied, with its date."""
    try:
        os.link(a, b)
    except OSError:
        shutil.copy2(a, b)


PER_SCAN = ("ignore", "scans", "fine", "names", "labels")      # choices for single scans or names: their files show it


def reusable(work, final):
    """Can files of an earlier save be kept as they are? Only if it was made with the same settings (choices
    for single scans aside); a file is kept only if its bytes are the same, too."""
    old, new = (core.read_json(os.path.join(d, "run_info.json")) for d in (final, work))
    common = lambda i: {k: v for k, v in (i.get("settings") or {}).items() if k not in PER_SCAN}
    return bool(old and new) and common(old) == common(new)


def _build_save(work, tmp, final=None):
    """Fill tmp with what work holds. A file whose bytes are the same as in the earlier save (final) is that
    same file, kept with its date; the others are copied from work. Returns the files kept."""
    kept = []
    for f in sorted(files_in(work)):
        a, b = os.path.join(work, f), os.path.join(tmp, f)
        os.makedirs(os.path.dirname(b), exist_ok=True)
        o = final and core.result_file(os.path.join(final, f))     # under its name before 1.6 in older results
        if o and f != "run_info.json" and os.path.isfile(o) and (os.path.samefile(a, o) or filecmp.cmp(a, o, shallow=False)):
            _link_or_copy(o, b)
            kept.append(f)
        elif "/raw_oriented/" in "/" + f:
            _link_or_copy(a, b)     # the turned TIFFs never change after processing
        else:
            shutil.copy2(a, b)
    return kept


def _rename(a, b, tries=5):
    """os.rename, tried again for a moment when another program holds a file (Windows: antivirus, a sync app, Excel)."""
    for i in range(tries):
        try:
            return os.rename(a, b)
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.2 * (i + 1))


def _recover(final, old):
    """An earlier save left beside the results by a swap that couldn't finish goes back before anything else, so the
    clean-up of a new save never deletes the only copy of it. With the folder there too, the swap did finish and the
    leftover is the save before it: removed as usual."""
    if os.path.isdir(old) and not os.path.exists(final):
        try:
            os.makedirs(os.path.dirname(final), exist_ok=True)
            _rename(old, final)
        except OSError as e:
            raise OSError(f"{os.path.basename(final)} was not saved: its earlier save is in {old} and couldn't be put back. "
                          "Close any program using the results folder and save again.") from e


def save_folder(work, final, stamp):
    """Move a reviewed working folder into the results folder: copy it, compare the copy with the
    original, swap it in for any earlier save, and only then remove the working copy. If anything
    fails before the swap, the working copy and the earlier save are left as they were. Only an earlier save
    is ever replaced, never scans or another folder of that name, and files someone added to it are kept.
    Files that are the same as in the earlier save are kept as they are, so only what changed is written.
    Returns {"written": [files], "kept": [files]}."""
    name, added = os.path.basename(final), set()
    if os.path.isdir(final) and files_in(final):
        if any(f.lower().endswith(".nd2") for f in files_in(final)):
            raise ValueError(f"{name} was not saved: {final} has scans in it, and saving would replace them. Choose another results folder on step 1.")
        if not os.path.exists(os.path.join(final, "run_info.json")):
            raise ValueError(f"{name} was not saved: {final} is there already and wasn't made by this app. Move or rename it, then save again.")
        try:
            added = added_files(final)
        except (OSError, ValueError, KeyError, TypeError):
            raise ValueError(f"{name} was not saved: the earlier results in {final} can't be read. Move or rename that folder, then save again.")
    rename_old(work)        # a working copy from before 1.6
    base = os.path.join(os.path.dirname(work), "." + os.path.basename(final))
    tmp, old, done = base + ".saving", base + ".old", base + ".done"
    _recover(final, old)
    for d in (tmp, old, done):
        shutil.rmtree(d, ignore_errors=True)
    try:
        kept = _build_save(work, tmp, final if reusable(work, final) else None)
        if not same_contents(work, tmp):
            raise OSError(f"{os.path.basename(final)} was not saved: the copy doesn't match. The working copy is kept.")
        info = core.read_json(os.path.join(tmp, "run_info.json"))
        info.update(saved=datetime.now().isoformat(timespec="seconds"), saved_token=stamp, files=sorted(files_in(tmp) - added))
        _write_info(tmp, info)
        for f in added - files_in(tmp):
            os.makedirs(os.path.dirname(os.path.join(tmp, f)), exist_ok=True)
            _link_or_copy(os.path.join(final, f), os.path.join(tmp, f))
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)      # the earlier save was not touched
        raise
    written = sorted(files_in(work) - set(kept))
    os.makedirs(os.path.dirname(final), exist_ok=True)
    if os.path.exists(final):
        _rename(final, old)
    try:
        _rename(tmp, final)
    except OSError as e:
        shutil.rmtree(tmp, ignore_errors=True)
        if os.path.exists(old):
            try:
                _rename(old, final)
            except OSError:
                raise OSError(f"{name} was not saved, and the earlier save couldn't be put back yet: it is safe in {old}. "
                              "Close any program using the results folder (Excel, a sync app) and save again: the app puts it back first.") from e
        raise
    shutil.rmtree(old, ignore_errors=True)
    try:
        os.rename(work, done)   # in one step, so a half-removed working copy is never shown
        shutil.rmtree(done, ignore_errors=True)
    except OSError:
        pass                    # a file is open (Windows): harmless, it matches what was saved
    return dict(written=written, kept=sorted(kept))


def work_token(info):
    """Identifies one state of a working folder: its processing run plus its last adjustment."""
    return f"{(info or {}).get('finished')}|{(info or {}).get('edits', 0)}"


def process_folder(src, dest, settings=None, progress=None, ij=None, adjustments=None, name=None):
    """Process one scan folder into dest. progress(done, total, message) is called as it goes.
    adjustments: {capture: {"FITC": [lo, hi], "TRITC": [lo, hi]}} display ranges that replace
    the experiment's for those captures (or, for a z-stack sum, the standard ones). name: what the
    folder is called in the experiment, if not by its own name.

    Returns the summary DataFrame. run_info.json is written last.
    """
    S = settings_with_defaults(settings)
    say = progress or (lambda *a: None)
    src = src.rstrip("/")
    name = name or os.path.basename(src)
    ignore, chosen = S["ignore"].get(name, []), S["scans"].get(name) or {}
    if S["layout"] == "auto":
        S["layout"] = survey.detect_layout({name: src}, S["ignore"])
    files = core.find_captures(src, ignore)
    if not files:
        raise ValueError(f"{src}: no captures")
    for p in files:
        if survey.read(p)["kind"] == "unreadable":
            raise ValueError(f"{os.path.basename(p)} can't be read. Copy it again, or leave it out on step 1.")
        if "FITC" not in survey.read(p)["channels"]:
            raise ValueError(f"{os.path.basename(p)} has no green (FITC) channel, so nothing can be counted.")
    red = any("TRITC" in survey.read(p)["channels"] for p in files)
    if S["threshold"] == "auto":
        S["threshold"] = "image"
    for sub in ("images", "raw_oriented", "particles"):
        os.makedirs(os.path.join(dest, sub), exist_ok=True)
    ri = os.path.join(dest, "run_info.json")
    if os.path.exists(ri):
        os.remove(ri)  # not complete until rewritten

    stacks = zstack.find(src, ignore)
    total = len(files) + len(stacks) + 1
    say(0, total, "reading stage positions")
    ori, warnings = check_layout(src, S["layout"], ignore, chosen)[:2]
    if S["engine"] == "imagej" and ij is None:
        from . import particles_ij as ij
        ij.start()

    rows, bands = [], []
    for i, p in enumerate(files, start=1):
        n = os.path.splitext(os.path.basename(p))[0]
        say(i - 1, total, f"processing {n}")
        ch, (sx, sy), um, when, bits = core.load(p)
        o = ori[n]
        rot = {k: core.rotate(v, o["rot"]) for k, v in ch.items()}
        top = 2 ** (bits or 12) - 1

        ranges = {**S["display"], **(adjustments or {}).get(n, {})}
        img = os.path.join(dest, "images")
        if "TD" in rot:
            td = core.td8(rot["TD"])
            Image.fromarray(td).save(os.path.join(img, f"{n}_brightfield.png"))
        order = [c for c in ("FITC", "TRITC", "TD") if c in rot]
        tifffile.imwrite(os.path.join(dest, "raw_oriented", f"{n}.tif"),
                         np.stack([rot[c] for c in order]), imagej=True,
                         resolution=(1 / um, 1 / um), metadata={"axes": "CYX", "unit": "um"})
        row = dict(folder=name, file=n, use=o["use"], cut=o["cut"], rotation_ccw_deg=o["rot"],
                   retake_of=o["retake_of"], set_by_hand=o["by_hand"], layout_flags=o["flags"],
                   acquired=when.isoformat(sep=" ") if when else "",
                   stage_x_um=round(sx), stage_y_um=round(sy), um_per_px=round(um, 4),
                   width_px=rot["FITC"].shape[1], height_px=rot["FITC"].shape[0])
        for cname, chan in core.CHANNELS.items():
            if chan not in ch:
                continue
            color = "green" if cname == "C1" else "red"
            row[f"{color}_saturated_pct"] = round(100 * float((ch[chan] >= top).mean()), 3)
            row[f"{color}_background"] = float(np.median(ch[chan]))
        row["focus"] = round(_focus(rot["TD"]), 5) if "TD" in rot else np.nan
        fields, b = render_capture(rot, n, o["use"], ranges, S, dest, ij)
        row.update(fields)
        bands += b
        rows.append(row)

    sums = zstack.process_all(
        stacks, dest, capture_positions(src, ignore), ori, adjustments,
        lambda i, n, d, t: say(len(files) + i, total, f"adding up {n}, slice {d} of {t}"),
        S["layout"] == "tube", S["display"] if not red else None, chosen)
    say(total - 1, total, "checking image quality")
    layout_warnings = list(warnings)
    summary, warnings = _write_tables(dest, pd.DataFrame(rows), bands, layout_warnings, S)
    info = {
        "folder": name, "source": os.path.abspath(src), "finished": datetime.now().isoformat(timespec="seconds"),
        "settings": {**{k: v for k, v in S.items() if k not in ("fine", "labels")}, "ignore": {name: ignore} if ignore else {},
                     "scans": {name: chosen} if chosen else {}},
        "versions": _versions(S["engine"]), "inputs": inputs_signature(src, ignore), "microscope": microscope(files),
        "channels": ["FITC", "TRITC"] if red else ["FITC"],
        "n_captures": len(files), "n_used": int(summary["use"].sum()), "warnings": warnings,
        "layout_warnings": layout_warnings, "zstacks": sums,
        "adjusted": {k: v for k, v in (adjustments or {}).items() if k in set(summary["file"])},
        "own_cutoffs": _own_cutoffs(summary, S), "file_names": core.FILE_NAMES,
    }
    _write_info(dest, info)
    again = colonies.chosen(adjustments)
    if again:
        colonies.add_to_folder(src, dest, again, lambda n, d, t: say(total - 1, total, f"finding colonies in {n}, slice {d} of {t}"))
    say(total, total, "done")
    return summary


def microscope(files):
    """How the captures were recorded, for the methods text: every value with its number of images."""
    out = {}
    for m in map(survey.read, files):
        for k in ("camera", "objective", "na", "pinhole_um", "laser", "gain"):
            v = json.dumps(m.get(k), sort_keys=True)
            out.setdefault(k, {})[v] = out.setdefault(k, {}).get(v, 0) + 1
    return {k: [[json.loads(v), n] for v, n in d.items()] for k, d in out.items()}


def folder_status(src, dest, settings=None):
    """'done', 'outdated' (inputs, settings or method changed), or 'new' (not processed). src None: the
    scans aren't here (results only), so the results count as done."""
    ri = os.path.join(dest, "run_info.json")
    if not os.path.exists(ri):
        return "new", None
    info = core.read_json(ri)
    if info is None:
        return "new", None
    return ("outdated" if what_changed(src, info, settings, dest) else "done"), info


def what_changed(src, info, settings=None, dest=None, name=None):
    """Why a folder needs processing again: the list of what differs from how it was processed. Without the
    scans it can't be processed, so then its results are taken as they are."""
    if src is None:
        return []
    S, was = settings_with_defaults(settings), info["settings"]
    name = name or info.get("folder") or os.path.basename(src.rstrip("/"))
    out = []
    if not same_files(info.get("inputs"), inputs_signature(src, S["ignore"].get(name, []))):
        old = (was.get("ignore") or {}).get(name, [])      # other files, or the same ones with a scan left out or taken back?
        out.append("scans" if set(old) != set(S["ignore"].get(name, [])) and same_files(info.get("inputs"), inputs_signature(src, old)) else "files")
    if S["threshold"] != "auto" and (was.get("threshold", "image") != S["threshold"] or
                                     S["threshold"] == "fixed" and settings_with_defaults(was)["count_from"] != S["count_from"]):
        out.append("counting")
    elif was.get("threshold_on") != S["threshold_on"]:
        out.append("counting")
    out += [what for k, what in (("display", "brightness"), ("min_size", "smallest"), ("engine", "engine")) if was.get(k) != S[k]]
    if S["layout"] != "auto" and was.get("layout", "tube") != S["layout"]:      # results from before there was a choice are tube cuts
        out.append("layout")
    elif dest and _turned_otherwise(src, info, S, dest, name):
        out.append("turned")
    if info.get("versions", {}).get("pipeline") != PIPELINE_VERSION or \
            was.get("threshold") == "fixed" and info.get("adjusted") and not info.get("own_cutoffs", False):
        out.append("method")
    return out


def write_experiment_summary(out_root, only=None):
    """Concatenate every finished folder's summary.csv into <out_root>/experiment_summary.csv. only: the
    folders of the experiment as it is now, so one that was renamed isn't in it twice."""
    parts = []
    names = None if only is None else {core.same(n) for n in only}
    mine = lambda folder: names is None or core.same(os.path.basename(folder)) in names
    for ri in sorted(core.matching(out_root, "*", "run_info.json")):
        if not mine(os.path.dirname(ri)):
            continue
        s = os.path.join(os.path.dirname(ri), "summary.csv")
        if os.path.exists(s):
            t = pd.read_csv(s)
            with open(ri) as fh:
                S = settings_with_defaults(json.load(fh).get("settings"))
            parts.append(t.assign(counted=counted_by(S, "red_count" in t), smallest_px=S["min_size"]))
    if parts:
        pd.concat(parts, ignore_index=True).to_csv(os.path.join(out_root, "experiment_summary.csv"), index=False)
    found = [pd.read_csv(p) for p in sorted(core.matching(out_root, "*", "colonies", "*.csv")) if mine(os.path.dirname(os.path.dirname(p)))]
    found = [t for t in found if len(t)]
    if found:
        pd.concat(found, ignore_index=True).to_csv(os.path.join(out_root, "experiment_colonies.csv"), index=False)
