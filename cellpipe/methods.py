"""A methods paragraph for a paper, written from what was recorded with the saved results.

Everything comes from each folder's run_info.json and summary.csv. What the results don't record
(microscope, objective, stain) is left as a [bracketed] gap. Returns the text plus notes about
anything to check before using it, such as folders processed with different settings.
"""
import json
import os

import pandas as pd

from . import brightness, pipeline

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
    gone = t[~t["use"].astype(bool)]
    retakes = int(gone["retake_of"].notna().sum()) if "retake_of" in gone else len(gone)
    sideless = len(gone) - retakes
    hand = t["set_by_hand"].astype(object).fillna("") if "set_by_hand" in t else pd.Series([], dtype=str)
    turned, kept = int(hand.str.contains("turned").sum()), int(hand.str.contains("used").sum())
    dropped = sum(len(v) for i in infos for v in (i["settings"].get("ignore") or {}).values())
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
    versions = same("software versions", lambda i: {k: v for k, v in i["versions"].items() if k != "app"})
    apps = sorted({i["versions"].get("app") or "" for i in infos})
    if "" in apps:
        notes.append("Some folders don't say which version of the app processed them: it was 1.4.0 or earlier. Process them again, or add the version yourself.")

    px = sorted({round(float(v), 3) for v in used["um_per_px"].dropna()})
    dims = sorted({(int(w), int(h)) for w, h in zip(used["width_px"], used["height_px"])})
    size = _join(f"{w} × {h} pixels" for w, h in dims)
    scale = f" ({_join(f'{p:g}' for p in px)} µm per pixel)" if px else ""
    adjusted = int(used["display_adjusted"].astype(bool).sum())
    # of those, the ones whose range was a suggestion of the app (learned from earlier adjustments) that was accepted
    took = {(i.get("folder"), f) for i in infos for f, a in (i.get("adjusted") or {}).items()
            if isinstance(a, dict) and a.get("source") == "suggested"}
    suggested = sum(1 for _, r in used.iterrows() if str(r["display_adjusted"]) == "True" and (r.get("folder"), r["file"]) in took)
    g, r = display["FITC"], display["TRITC"]

    def recorded(key, show=str):
        """Each value of a microscope setting in the images, or None if a folder doesn't record it."""
        if not all((i.get("microscope") or {}).get(key) for i in infos):
            return None
        vals = {json.dumps(v, sort_keys=True): v for i in infos for v, _ in i["microscope"][key]}
        return None if None in vals.values() else [show(v) for _, v in sorted(vals.items())]

    camera, objective, na = recorded("camera"), recorded("objective"), recorded("na", lambda v: f"{v:g}")
    scope = ((f"a {_join(camera)} confocal microscope" if camera else "a [Nikon confocal microscope]")
             + (f" with a {_join(objective)} objective" + (f" (NA {_join(na)})" if na else "") if objective else " with a [objective]"))
    light = lambda v: _join(f"{c} {x:g}" for c, x in sorted(v.items())) if v else ""
    laser, gain = recorded("laser", light), recorded("gain", light)
    if laser and gain and len(laser) == len(gain) == 1 and laser[0] and gain[0]:
        scope += f" at the same laser power setting ({laser[0]}) and detector gain ({gain[0]}) for every image"
    differ = []
    for key, what, vals in (("laser", "laser power", laser), ("gain", "detector gain", gain)):
        if vals and len(vals) > 1:
            seen = {}
            for v, _ in (x for i in infos for x in i["microscope"][key]):
                for color, x in (v or {}).items():
                    seen.setdefault(color, set()).add(x)
            differ += [f"{what} ({color}) ranged from {min(x):g} to {max(x):g}" for color, x in sorted(seen.items()) if len(x) > 1]
            notes.append(f"The images were recorded with different {what} ({'; '.join(vals)}), so brightness and area "
                         "aren't directly comparable between all of them.")
    red = "red_count" in used and used["red_count"].notna().any()
    cut = same("ways of setting the threshold", lambda i: i["settings"].get("threshold", "image"))
    share = same("levels from which pixels count", lambda i: pipeline.settings_with_defaults(i["settings"])["count_from"]
                 if i["settings"].get("threshold") == "fixed" else None)
    layouts = {i["settings"].get("layout", "tube") for i in infos}
    s = [f"Confocal images of stained colonies were acquired on {scope} as "
         f"[12-bit] images of {size}{scale}, with "
         + ("green fluorescence (FITC; [counterstain, all bacteria]), red fluorescence (TRITC; [dead-cell stain]) and "
            "brightfield channels. " if red else "green fluorescence (FITC; [stain or fluorescent protein]) and brightfield channels. ") +
         f"In total, {_n(len(used), 'image')} from {_n(len(infos), 'scan folder')} were analyzed"
         + (f"; {_n(retakes, 'image')} retaken at the same stage position {'was' if retakes == 1 else 'were'} "
            "replaced by the newer image." if retakes else ".")
         + (f" {_n(sideless, 'image')} that belonged to no cross-section {'was' if sideless == 1 else 'were'} not used." if sideless else "")
         + (f" By hand, {_join(hands)}." if (hands := [f"{_n(k, 'image')} {'was' if k == 1 else 'were'} {what}" for k, what in (
             (turned, "turned"), (kept, "kept that the rules would have left out"), (dropped, "left out")) if k]) else "")]
    s.append("Images were processed with a custom Python pipeline (Microscopy Image Processing, "
             f"{'versions' if len(apps) > 1 else 'version'} {_join(a or '[version]' for a in apps)}; https://github.com/enpuyou/microscopy-image-processing)."
             + (" Scans were grouped into tube cross-sections by stage position and rotated in steps of 90° so that the "
                "tube center was on the left of every image." if layouts == {"tube"} else ""))
    ranges = ((f"Fixed display ranges were applied to all images (green {g[0]}–{g[1]}, red {r[0]}–{r[1]})" if red
               else f"One display range was applied to all images (green {g[0]}–{g[1]})")
              + (f", except {_n(adjusted, 'image')} whose ranges were adjusted individually" if adjusted else "")
              + (f" ({'it was' if adjusted == 1 else f'{suggested} of them ' + ('was' if suggested == 1 else 'were')} set by accepting a range suggested by the software, "
                 "learned from the same person's earlier adjustments)" if suggested else ""))
    tool = (f"ImageJ {versions.get('imagej', '')}".strip() if engine == "imagej"
            else f"a Python implementation of the ImageJ {IMAGEJ} algorithms")
    where = ("the resulting 8-bit image of each channel" if on == "display"
             else "the unscaled raw image of each channel")
    if cut == "fixed":
        raw = {c: brightness.cutoff(display[c], share[c]) for c in share}
        if red:
            level = (f"{share['FITC']:g}% of the way" if share["FITC"] == share["TRITC"] else
                     f"{share['FITC']:g}% (green) and {share['TRITC']:g}% (red) of the way") + " from the lower to the upper end of the range"
            level += f" (green {raw['FITC']:g}, red {raw['TRITC']:g})"
        else:
            level = (f"{share['FITC']:g}% of the way from the lower to the upper end of this range" if share["FITC"]
                     else "the lower end of this range") + f" ({raw['FITC']:g})"
    seg = (f"Pixels brighter than {level} were counted as stained, the same cutoff for every image"
           + (f" except the {_n(adjusted, 'image')} adjusted individually, where it was the same share of their own range"
              if adjusted else "") if cut == "fixed" else
           "Each channel was segmented with the ImageJ \"Default\" automatic threshold (dark background), "
           f"picked separately for every image on {where}")
    s.append(f"{ranges}. {seg}, and particles were measured with Analyze Particles "
             f"(8-connected, {'no minimum size' if min_size <= 1 else f'minimum size {min_size} pixels'}), using {tool}.")
    s.append("Stained area is given as a percentage of the image area." if not red else "Pixels above the red threshold were classed as dead, whether or not they were also green, and pixels "
             "above the green threshold only as live. Live and dead area are given as a percentage of the image area, "
             "and the dead share as dead area / (live + dead area).")
    if differ:
        s.append(f"{_join(differ).capitalize()} between images and were not corrected for.")
    libs = [f"{label} {versions[k]}" for k, label in (("python", "Python"), ("nd2", "nd2"), ("numpy", "NumPy"),
            ("scipy", "SciPy"), ("pandas", "pandas")) if versions.get(k)]
    if libs:
        s.append(f"Software versions: {_join(libs)}.")
    if adjusted:
        notes.append(f"{adjusted:,} of {_n(len(used), 'image')} had brightness and contrast adjusted by hand"
                     + (f", {suggested} of them accepted from a suggestion" if suggested else "") + ". "
                     + "This also moves the threshold, so say why they were adjusted.")
    if len(px) > 1:
        notes.append("The images have different pixel sizes, so areas in pixels aren't comparable between them.")
    return {"text": "\n\n".join([s[0], " ".join(s[1:])]), "notes": notes}
