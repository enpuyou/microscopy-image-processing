"""A methods paragraph for a paper, written from what was recorded with the saved results.

Everything comes from each folder's run_info.json and summary.csv. What the results don't record
(microscope, objective, stain) is left as a [bracketed] gap. Returns the text plus notes about
anything to check before using it, such as folders processed with different settings.
"""
import json
import os

import pandas as pd

IMAGEJ = "1.54p"   # the ImageJ version the Python engine was ported from


def _join(items):
    items = [str(i) for i in items]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _n(n, word):
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def write(out_root, folders):
    """{"text", "notes"} for the given saved folders."""
    infos, tables = [], []
    for name in folders:
        try:
            with open(os.path.join(out_root, name, "run_info.json")) as fh:
                info = json.load(fh)
            table = pd.read_csv(os.path.join(out_root, name, "summary.csv"))
        except (OSError, ValueError):
            continue
        infos.append(info)
        tables.append(table)
    if not infos:
        raise ValueError("No folder is saved yet. Save some on step 4 first.")
    t = pd.concat(tables, ignore_index=True)
    used = t[t["use"].astype(bool)]
    retakes = len(t) - len(used)
    notes = []

    def same(label, get):
        """The value shared by all folders; a note when they differ (the first is then used)."""
        vals = {json.dumps(get(i), sort_keys=True) for i in infos}
        if len(vals) > 1:
            notes.append(f"The folders were processed with different {label}. Process them again with the same "
                         "settings, or describe both.")
        return get(infos[0])

    engine = same("engines", lambda i: i["settings"]["engine"])
    min_size = same("smallest particle sizes", lambda i: i["settings"]["min_size"])
    on = same("threshold inputs", lambda i: i["settings"]["threshold_on"])
    display = same("brightness and contrast ranges", lambda i: i["settings"]["display"])
    versions = same("software versions", lambda i: i["versions"])

    px = sorted({round(float(v), 3) for v in used["um_per_px"].dropna()})
    dims = sorted({(int(w), int(h)) for w, h in zip(used["width_px"], used["height_px"])})
    size = _join(f"{w} × {h} pixels" for w, h in dims)
    scale = f" ({_join(f'{p:g}' for p in px)} µm per pixel)" if px else ""
    adjusted = int(used["display_adjusted"].astype(bool).sum())
    g, r = display["FITC"], display["TRITC"]

    s = [f"Confocal images of stained colonies were acquired on a [Nikon confocal microscope, objective] as "
         f"[12-bit] images of {size}{scale}, with green fluorescence (FITC; [counterstain, all bacteria]), red "
         f"fluorescence (TRITC; [dead-cell stain]) and brightfield channels. "
         f"In total, {_n(len(used), 'image')} from {_n(len(infos), 'scan folder')} were analyzed"
         + (f"; {_n(retakes, 'image')} retaken at the same stage position {'was' if retakes == 1 else 'were'} "
            "replaced by the newer image." if retakes else ".")]
    s.append("Images were processed with a custom Python pipeline (THB Confocal Process, "
             f"version {versions.get('pipeline', '?')}; https://github.com/enpuyou/thb-confocal-process). "
             "Scans were grouped into tube cross-sections by stage position and rotated in steps of 90° so that the "
             "tube center was on the left of every image.")
    ranges = (f"Fixed display ranges were applied to all images (green {g[0]}–{g[1]}, red {r[0]}–{r[1]})"
              + (f", except {_n(adjusted, 'image')} whose ranges were adjusted individually" if adjusted else ""))
    tool = (f"ImageJ {versions.get('imagej', '')}".strip() if engine == "imagej"
            else f"a Python implementation of the ImageJ {IMAGEJ} algorithms")
    where = ("the resulting 8-bit image of each channel" if on == "display"
             else "the unscaled raw image of each channel")
    s.append(f"{ranges}. Each channel was segmented with the ImageJ \"Default\" automatic threshold (dark background), "
             f"picked separately for every image on {where}, and particles were measured with Analyze Particles "
             f"(8-connected, {'no minimum size' if min_size <= 1 else f'minimum size {min_size} pixels'}), using {tool}.")
    s.append("Pixels above the red threshold were classed as dead, whether or not they were also green, and pixels "
             "above the green threshold only as live. Live and dead area are given as a percentage of the image area, "
             "and the dead share as dead area / (live + dead area).")
    libs = [f"{label} {versions[k]}" for k, label in (("python", "Python"), ("nd2", "nd2"), ("numpy", "NumPy"),
            ("scipy", "SciPy"), ("pandas", "pandas")) if versions.get(k)]
    if libs:
        s.append(f"Software versions: {_join(libs)}.")
    if adjusted:
        notes.append(f"{_n(adjusted, 'image')} had brightness and contrast adjusted by hand. This also moves the "
                     "threshold, so say why they were adjusted.")
    if len(px) > 1:
        notes.append("The images have different pixel sizes, so areas in pixels aren't comparable between them.")
    return {"text": "\n\n".join([s[0], " ".join(s[1:])]), "notes": notes}
