"""Save raw (unrotated) and auto-oriented PNGs of every Captured*.nd2 in a folder,
so the automatic orientation can be checked by eye.

Usage:
    uv run preview_orientation.py <folder_with_nd2> [<folder> ...]

Output goes to preview/<folder name>/:
    raw/<name>_composite.png   green (FITC) + red (TRITC), as acquired
    raw/<name>_TD.png          brightfield, as acquired
    oriented/<name>_composite.png  rotated so tube center is LEFT, outer layer RIGHT
    oriented/<name>_TD.png         brightfield, rotated the same way
    sheet.png                  rotated TD next to rotated composite, grouped by cut
    orientation.csv            stage position, cut, rotation, retake/flags per file

Orientation rule (verified against 8/8 manual rotations in A2_P1):
    captures are grouped into cuts of 4 scans by stage position (k-means),
    angle = direction from cut center to capture in stage coordinates,
    rotation (CCW, snapped to 90 deg) = (180 - angle) mod 360.
"""
import csv
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

from cellpipe.core import composite as _comp, display8, find_captures, load as _load, orientations, td8


def composite(g, r):
    return _comp(display8(g, "FITC"), display8(r, "TRITC"))


def load(path):
    ch, pos, _, when, _bits = _load(path)
    return ch, pos, when


def label(im, text):
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, im.width, 20], fill=(40, 40, 40))
    d.text((5, 4), text, fill="white")
    return im


def run(folder):
    folder = folder.rstrip("/")
    out = os.path.join("preview", os.path.basename(folder))
    for sub in ("raw", "oriented"):
        os.makedirs(os.path.join(out, sub), exist_ok=True)

    files = find_captures(folder)
    data, pos, times = {}, {}, {}
    for p in files:
        n = os.path.splitext(os.path.basename(p))[0]
        data[n], pos[n], times[n] = load(p)
    ori, warnings = orientations(pos, times)

    rows, pairs = [], []
    for n in sorted(ori, key=lambda n: (ori[n]["cut"], ori[n]["rot"], not ori[n]["use"], n)):
        ch, o = data[n], ori[n]
        raw = composite(ch["FITC"], ch["TRITC"])
        Image.fromarray(raw).save(os.path.join(out, "raw", f"{n}_composite.png"))
        if "TD" in ch:
            Image.fromarray(td8(ch["TD"])).save(os.path.join(out, "raw", f"{n}_TD.png"))
        k = o["rot"] // 90
        rotated = np.ascontiguousarray(np.rot90(raw, k))
        Image.fromarray(rotated).save(os.path.join(out, "oriented", f"{n}_composite.png"))
        td_rot = np.ascontiguousarray(np.rot90(td8(ch["TD"]), k)) if "TD" in ch else np.zeros(raw.shape[:2], np.uint8)
        Image.fromarray(td_rot).save(os.path.join(out, "oriented", f"{n}_TD.png"))
        rows.append(dict(file=n, stage_x_um=round(pos[n][0]), stage_y_um=round(pos[n][1]),
                         cut=o["cut"], use=o["use"], offset_x_um=round(o["dx"]), offset_y_um=round(o["dy"]),
                         rotation_ccw_deg=o["rot"], exact_rotation_deg=round(o["exact"], 1),
                         retake_of=o["retake_of"], flags=o["flags"]))
        pairs.append((n, o, td_rot, rotated))

    with open(os.path.join(out, "orientation.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    # sheet: one row per capture -> [rotated TD | rotated composite]
    T = 360
    sheet = Image.new("RGB", (2 * T + 10, len(pairs) * (T + 6)), "white")
    for i, (n, o, td, rot) in enumerate(pairs):
        a = label(Image.fromarray(td).convert("RGB").resize((T, T)),
                  f"{n}  TD  cut {o['cut']}  rot {o['rot']} CCW" + ("" if o["use"] else "  RETAKE-not used"))
        b = label(Image.fromarray(rot).resize((T, T)),
                  ("CHECK: " + o["flags"]) if o["flags"] else f"{n}  composite   <- center | outer ->")
        sheet.paste(a, (0, i * (T + 6)))
        sheet.paste(b, (T + 10, i * (T + 6)))
    sheet.save(os.path.join(out, "sheet.png"))
    print(f"{folder}: {len(pairs)} captures -> {out}/")
    for w in warnings:
        print(f"  WARNING: {w}")
    for r in rows:
        print(f"  {r['file']:12s} cut {r['cut']}  rotate {r['rotation_ccw_deg']:3d} CCW"
              + ("" if r["use"] else f"  (retake of {r['retake_of']}, not used)"))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for f in sys.argv[1:]:
        run(f)
