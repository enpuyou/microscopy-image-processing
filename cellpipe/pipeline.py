"""Process one scan folder (e.g. A3_P1) into a complete, self-contained output folder.

Used by both the command line (process.py) and the web app (app.py).

Output, in <dest>/:
    images/<name>.png             green + red composite, oriented, fixed brightness/contrast
    images/<name>_C1.png, _C2.png green (FITC, live) and red (TRITC, dead) channels
    images/<name>_TD.png          brightfield, oriented
    images/<name>_outlines.png    composite with counted particles outlined
                                  (white = green channel, magenta = red channel)
    images/thumbs/*.jpg           small copies for the web app
    raw_oriented/<name>.tif       oriented raw 16-bit channels (FITC, TRITC, TD), for re-checking in Fiji
    particles/<name>_C1.csv, _C2.csv   one row per particle: Area, X, Y, Circ., AR, Round, Solidity (pixels)
    summary.csv                   one row per capture: layout, colony counts, live/dead area, quality checks
    area_profile.csv              live and dead pixels in 16 bands from the tube-center side to the outer side
    warnings.txt                  layout and quality problems (empty if none)
    run_info.json                 settings, versions, input files; written last, so its presence
                                  means the folder finished
"""
import filecmp
import glob
import json
import os
import shutil
import platform
from datetime import datetime
from importlib import metadata

import numpy as np
import pandas as pd
import tifffile
from PIL import Image
from scipy import ndimage

from . import core, particles_py

PIPELINE_VERSION = "1.1"   # 1.1: live/dead by area, red = dead, green without red = live
PROFILE_BANDS = 16

DEFAULTS = {
    "engine": "python",            # python | imagej (identical results; imagej needs Java 21)
    "min_size": 1,                 # smallest particle in pixels (1 keeps every particle, as the old Fiji script did)
    "threshold_on": "display",     # 8-bit image after the display range (as the old Fiji macro did), or the raw 12-bit channel
    "display": {"FITC": [500, 3600], "TRITC": [1000, 3100]},
    "qc": {
        "saturated_pct": 0.5,      # flag if more than this % of a channel's pixels are at the maximum
        "focus_ratio": 0.5,        # flag if brightfield sharpness < this x the folder median
    },
}

THUMB = 480


def settings_with_defaults(s=None):
    out = json.loads(json.dumps(DEFAULTS))
    for k, v in (s or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k].update(v)
        else:
            out[k] = v
    return out


def find_scan_folders(root):
    """Scan folders under root: root itself if it holds Captured*.nd2, else its subfolders that do."""
    if core.find_captures(root):
        return [root]
    subs = sorted(d for d in glob.glob(os.path.join(root, "*")) if os.path.isdir(d))
    return [d for d in subs if core.find_captures(d)]


def same_files(a, b):
    """Two input signatures describe the same scans: same file names and sizes. Modification times
    are kept in the signature but not compared, because copying scans (a download, a zip, a cloud
    drive) often resets them while the files are the same."""
    return [list(x[:2]) for x in (a or [])] == [list(x[:2]) for x in (b or [])]


def inputs_signature(folder):
    """Names, sizes and modification times of the input files (to detect changed inputs)."""
    sig = []
    for p in core.find_captures(folder):
        st = os.stat(p)
        sig.append([os.path.basename(p), st.st_size, int(st.st_mtime)])
    return sig


def check_layout(folder):
    """Fast layout check from metadata only. Returns (orientation info, warnings, n captures)."""
    pos, times = {}, {}
    for p in core.find_captures(folder):
        n = os.path.splitext(os.path.basename(p))[0]
        pos[n], times[n] = core.read_meta(p)
    if not pos:
        return {}, ["no Captured*.nd2 files"], 0
    ori, warnings = core.orientations(pos, times)
    return ori, warnings, len(pos)


def _versions(engine):
    v = {"pipeline": PIPELINE_VERSION, "python": platform.python_version()}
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


def _thumb(arr, path):
    im = Image.fromarray(arr)
    im.thumbnail((THUMB, THUMB))
    im.convert("RGB").save(path, quality=88)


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
    (summary fields, band rows). ranges: {"FITC": [lo, hi], "TRITC": [lo, hi]}."""
    img = os.path.join(dest, "images")
    g8 = core.display8(rot["FITC"], "FITC", ranges)
    r8 = core.display8(rot["TRITC"], "TRITC", ranges)
    comp = core.composite(g8, r8)
    zero = np.zeros_like(g8)
    Image.fromarray(comp).save(os.path.join(img, f"{n}.png"))
    Image.fromarray(np.dstack([zero, g8, zero])).save(os.path.join(img, f"{n}_C1.png"))
    Image.fromarray(np.dstack([r8, zero, zero])).save(os.path.join(img, f"{n}_C2.png"))
    _thumb(comp, os.path.join(img, "thumbs", f"{n}.jpg"))
    red_px, green_px, yellow_px = core.count_rgy_pixels(comp)
    tot = comp.shape[0] * comp.shape[1]
    adjusted = any(list(ranges[c]) != list(S["display"][c]) for c in ("FITC", "TRITC"))
    row = dict(green_display_lo=ranges["FITC"][0], green_display_hi=ranges["FITC"][1],
               red_display_lo=ranges["TRITC"][0], red_display_hi=ranges["TRITC"][1], display_adjusted=adjusted)
    overlay = comp.copy()
    masks = {}
    for cname, chan in core.CHANNELS.items():
        color = "green" if cname == "C1" else "red"
        source = rot[chan] if S["threshold_on"] == "raw" else (g8 if chan == "FITC" else r8)
        label = f"{n}_{cname}"
        if S["engine"] == "imagej":
            df, thr = ij.run(source, label, min_size=S["min_size"])
        else:
            df, thr = particles_py.run(source, label, min_size=S["min_size"])
        df.to_csv(os.path.join(dest, "particles", f"{label}.csv"), index=False)
        mask, _ = particles_py.threshold_mask(source)
        if S["min_size"] > 0:
            lab, k = ndimage.label(mask, structure=np.ones((3, 3), bool))
            sizes = np.bincount(lab.ravel())
            mask = (sizes >= S["min_size"])[lab] & mask
        masks[color] = mask
        overlay[_outline(mask)] = (255, 255, 255) if cname == "C1" else (255, 0, 255)
        row[f"{color}_count"] = len(df)
        row[f"{color}_area_px"] = int(df["Area"].sum()) if len(df) else 0
        if S["threshold_on"] == "raw":
            row[f"{color}_threshold"] = round(thr, 1)
        else:  # 8-bit level -> lowest raw value that reaches it, so it reads on the same 0-4095 scale
            lo, hi = ranges[chan]
            row[f"{color}_threshold_8bit"] = int(thr)
            row[f"{color}_threshold"] = round(lo + thr * (hi - lo) / 255, 1)
        row.update(_size_bins(df, color))
    Image.fromarray(overlay).save(os.path.join(img, f"{n}_outlines.png"))
    _thumb(overlay, os.path.join(img, "thumbs", f"{n}_outlines.jpg"))

    # Live/dead by area, one label per pixel. Green is a counterstain and red marks dead cells,
    # so a red pixel is dead (with or without green) and a green pixel with no red is live.
    # A colony can be part live, part dead.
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
    edges = np.linspace(0, live.shape[1], PROFILE_BANDS + 1).astype(int)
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
            if r[f"{color}_saturated_pct"] > q["saturated_pct"]:
                f.append(f"{r[f'{color}_saturated_pct']:.1f}% of {color} pixels saturated")
            if r[f"{color}_count"] == 0:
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
    with open(os.path.join(dest, "warnings.txt"), "w") as fh:
        fh.write("\n".join(warnings) + ("\n" if warnings else ""))
    return summary, warnings


def _write_info(dest, info):
    ri = os.path.join(dest, "run_info.json")
    with open(ri + ".tmp", "w") as fh:
        json.dump(info, fh, indent=2)
    os.replace(ri + ".tmp", ri)


def adjust_capture(dest, file, ranges, settings, ij=None):
    """Redo one processed capture with new display ranges (None = the experiment's), from its
    turned raw TIFF. Updates the images, particles, summary.csv, area_profile.csv and run_info."""
    S = settings_with_defaults(settings)
    info = json.load(open(os.path.join(dest, "run_info.json")))
    ranges = {**S["display"], **(ranges or {})}
    arr = tifffile.imread(os.path.join(dest, "raw_oriented", f"{file}.tif"))
    rot = {"FITC": arr[0], "TRITC": arr[1]}
    summary = pd.read_csv(os.path.join(dest, "summary.csv"))
    bands = pd.read_csv(os.path.join(dest, "area_profile.csv"))
    i = summary.index[summary["file"] == file]
    if not len(i):
        raise ValueError(f"{file} is not in this folder")
    i = i[0]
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
                adjusted=_adjusted(summary))
    _write_info(dest, info)
    return summary[summary["file"] == file].iloc[0].to_dict()


def _fill_ranges(summary, S):
    """Folders processed before per-capture ranges existed have no range columns: they used the
    experiment's display ranges, so fill those in (in place)."""
    cols = {"green_display_lo": S["display"]["FITC"][0], "green_display_hi": S["display"]["FITC"][1],
            "red_display_lo": S["display"]["TRITC"][0], "red_display_hi": S["display"]["TRITC"][1],
            "display_adjusted": False}
    for k, v in cols.items():
        if k not in summary.columns:
            summary[k] = v
        summary[k] = summary[k].astype(object).where(summary[k].notna(), v)


def _adjusted(summary):
    return {r.file: {"FITC": [int(r.green_display_lo), int(r.green_display_hi)],
                     "TRITC": [int(r.red_display_lo), int(r.red_display_hi)]}
            for r in summary.itertuples() if str(r.display_adjusted) == "True"}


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
    shutil.copytree(src, dest, copy_function=link_or_copy, ignore=shutil.ignore_patterns(".DS_Store"))


def same_contents(a, b):
    """Do two folders hold the same files with the same bytes? (.DS_Store is ignored.)"""
    def files(d):
        return {os.path.relpath(os.path.join(r, f), d) for r, _, fs in os.walk(d) for f in fs if f != ".DS_Store"}
    fa = files(a)
    return fa == files(b) and all(
        os.path.samefile(os.path.join(a, f), os.path.join(b, f)) or
        filecmp.cmp(os.path.join(a, f), os.path.join(b, f), shallow=False) for f in fa)


def save_folder(work, final, stamp):
    """Move a reviewed working folder into the results folder: copy it, compare the copy with the
    original, swap it in for any earlier save, and only then remove the working copy. If anything
    fails before the swap, the working copy and the earlier save are left as they were."""
    base = os.path.join(os.path.dirname(work), "." + os.path.basename(final))
    tmp, old, done = base + ".saving", base + ".old", base + ".done"
    for d in (tmp, old, done):
        shutil.rmtree(d, ignore_errors=True)
    copy_results(work, tmp)
    if not same_contents(work, tmp):
        shutil.rmtree(tmp, ignore_errors=True)
        raise OSError(f"{os.path.basename(final)} was not saved: the copy doesn't match. The working copy is kept.")
    info = json.load(open(os.path.join(tmp, "run_info.json")))
    info.update(saved=datetime.now().isoformat(timespec="seconds"), saved_token=stamp)
    _write_info(tmp, info)
    os.makedirs(os.path.dirname(final), exist_ok=True)
    if os.path.exists(final):
        os.rename(final, old)
    try:
        os.rename(tmp, final)
    except OSError:
        if os.path.exists(old):
            os.rename(old, final)
        raise
    shutil.rmtree(old, ignore_errors=True)
    try:
        os.rename(work, done)   # in one step, so a half-removed working copy is never shown
        shutil.rmtree(done, ignore_errors=True)
    except OSError:
        pass                    # a file is open (Windows): harmless, it matches what was saved


def work_token(info):
    """Identifies one state of a working folder: its processing run plus its last adjustment."""
    return f"{(info or {}).get('finished')}|{(info or {}).get('edits', 0)}"


def process_folder(src, dest, settings=None, progress=None, ij=None, adjustments=None):
    """Process one scan folder into dest. progress(done, total, message) is called as it goes.
    adjustments: {capture: {"FITC": [lo, hi], "TRITC": [lo, hi]}} display ranges that replace
    the experiment's for those captures.

    Returns the summary DataFrame. run_info.json is written last.
    """
    S = settings_with_defaults(settings)
    say = progress or (lambda *a: None)
    src = src.rstrip("/")
    name = os.path.basename(src)
    files = core.find_captures(src)
    if not files:
        raise ValueError(f"{src}: no Captured*.nd2 files")
    for sub in ("images", "images/thumbs", "raw_oriented", "particles"):
        os.makedirs(os.path.join(dest, sub), exist_ok=True)
    ri = os.path.join(dest, "run_info.json")
    if os.path.exists(ri):
        os.remove(ri)  # not complete until rewritten

    total = len(files) + 1
    say(0, total, "reading stage positions")
    ori, warnings = check_layout(src)[:2]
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
            Image.fromarray(td).save(os.path.join(img, f"{n}_TD.png"))
            _thumb(td, os.path.join(img, "thumbs", f"{n}_TD.jpg"))
        order = [c for c in ("FITC", "TRITC", "TD") if c in rot]
        tifffile.imwrite(os.path.join(dest, "raw_oriented", f"{n}.tif"),
                         np.stack([rot[c] for c in order]), imagej=True,
                         resolution=(1 / um, 1 / um), metadata={"axes": "CYX", "unit": "um"})
        row = dict(folder=name, file=n, use=o["use"], cut=o["cut"], rotation_ccw_deg=o["rot"],
                   retake_of=o["retake_of"], layout_flags=o["flags"],
                   acquired=when.isoformat(sep=" ") if when else "",
                   stage_x_um=round(sx), stage_y_um=round(sy), um_per_px=round(um, 4),
                   width_px=rot["FITC"].shape[1], height_px=rot["FITC"].shape[0])
        for cname, chan in core.CHANNELS.items():
            color = "green" if cname == "C1" else "red"
            row[f"{color}_saturated_pct"] = round(100 * float((ch[chan] >= top).mean()), 3)
            row[f"{color}_background"] = float(np.median(ch[chan]))
        row["focus"] = round(_focus(rot["TD"]), 5) if "TD" in rot else np.nan
        fields, b = render_capture(rot, n, o["use"], ranges, S, dest, ij)
        row.update(fields)
        bands += b
        rows.append(row)

    say(len(files), total, "checking image quality")
    layout_warnings = list(warnings)
    summary, warnings = _write_tables(dest, pd.DataFrame(rows), bands, layout_warnings, S)
    info = {
        "folder": name, "source": os.path.abspath(src), "finished": datetime.now().isoformat(timespec="seconds"),
        "settings": S, "versions": _versions(S["engine"]), "inputs": inputs_signature(src),
        "n_captures": len(files), "n_used": int(summary["use"].sum()), "warnings": warnings,
        "layout_warnings": layout_warnings,
        "adjusted": {k: v for k, v in (adjustments or {}).items() if k in set(summary["file"])},
    }
    _write_info(dest, info)
    say(total, total, "done")
    return summary


def folder_status(src, dest, settings=None):
    """'done', 'outdated' (inputs or settings changed), or 'new' (not processed). src None: the
    scans aren't here (results only), so only settings and method are compared."""
    ri = os.path.join(dest, "run_info.json")
    if not os.path.exists(ri):
        return "new", None
    try:
        info = json.load(open(ri))
    except (OSError, ValueError):
        return "new", None
    S = settings_with_defaults(settings)
    same_inputs = src is None or same_files(info.get("inputs"), inputs_signature(src))
    same_settings = all(info["settings"].get(k) == S[k] for k in ("engine", "min_size", "threshold_on", "display"))
    same_version = info.get("versions", {}).get("pipeline") == PIPELINE_VERSION
    return ("done" if same_inputs and same_settings and same_version else "outdated"), info


def write_experiment_summary(out_root):
    """Concatenate every finished folder's summary.csv into <out_root>/experiment_summary.csv."""
    parts = []
    for ri in sorted(glob.glob(os.path.join(out_root, "*", "run_info.json"))):
        s = os.path.join(os.path.dirname(ri), "summary.csv")
        if os.path.exists(s):
            parts.append(pd.read_csv(s))
    if parts:
        pd.concat(parts, ignore_index=True).to_csv(os.path.join(out_root, "experiment_summary.csv"), index=False)
