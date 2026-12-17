"""Loading, orientation and image rendering shared by every engine."""
import glob
import math
import os
from datetime import datetime

import nd2
import numpy as np
from scipy.cluster.vq import kmeans2

# Fixed display ranges (raw 12-bit values -> 0..255). Typical of the manual
# brightness/contrast used for A2_P1. Only affects saved images, not analysis.
DISPLAY = {"FITC": (500, 3600), "TRITC": (1000, 3100)}

# Old-script channel naming: C1 = FITC (green, live), C2 = TRITC (red, dead)
CHANNELS = {"C1": "FITC", "C2": "TRITC"}


def matching(folder, *pattern):
    """glob in a folder whose own name may have [ ] or * in it."""
    return glob.glob(os.path.join(glob.escape(folder), *pattern))


def find_captures(folder, ignore=()):
    """The single images in a folder, recognised by their contents, so a misnamed one isn't missed.
    Z-stacks and stitched images aren't captures. ignore: names the user left out."""
    from . import survey
    return sorted((p for p in matching(folder, "*.nd2")
                   if os.path.splitext(os.path.basename(p))[0] not in ignore and survey.is_capture(p)), key=natural_key)


def natural_key(path):
    """'Captured 2' before 'Captured 10'; plain 'Captured' first."""
    import re
    name = os.path.splitext(os.path.basename(path))[0]
    return [int(t) if i % 2 else t.lower() for i, t in enumerate(re.split(r"(\d+)", name))]


def _when(f):
    date = (f.text_info or {}).get("date", "")
    for fmt in ("%m/%d/%Y %I:%M:%S %p", "%d/%m/%Y %H:%M:%S"):
        try:
            return datetime.strptime(" ".join(date.split()), fmt)
        except ValueError:
            pass
    return None


def read_meta(path):
    """Stage position (um) and acquisition time, without reading the pixels (fast)."""
    with nd2.ND2File(path) as f:
        sp = f.frame_metadata(0).channels[0].position.stagePositionUm
        return (sp.x, sp.y), _when(f)


def load(path):
    """Return ({channel: 2D uint16 array}, (stage x, stage y) in um, um per pixel,
    acquisition time, significant bits per pixel)."""
    with nd2.ND2File(path) as f:
        names = [c.channel.name for c in f.metadata.channels]
        sp = f.frame_metadata(0).channels[0].position.stagePositionUm
        arr = f.asarray()
        um = f.voxel_size().x
        bits = f.metadata.channels[0].volume.bitsPerComponentSignificant
        when = _when(f)
    return {n: arr[i] for i, n in enumerate(names)}, (sp.x, sp.y), um, when, bits


# --- orientation -----------------------------------------------------------
# Layout of one position folder (e.g. A3_P1): 2 cuts of the tube x 4 scans per cut
# (top/bottom/left/right of the cut). These limits drive the sanity checks.
SCANS_PER_CUT = 4
RETAKE_UM = 1000        # two captures closer than this are the same spot (a retake)
MAX_ANGLE_OFF = 30      # a scan's direction may be at most this far from a pure 90-degree side
RADIUS_SPREAD = 0.5     # scan distances to their cut center may differ by at most +-50% of the median


def _retake_groups(names, P):
    """Group captures that sit at (almost) the same stage spot. Returns list of name lists."""
    groups, seen = [], set()
    for i, n in enumerate(names):
        if n in seen:
            continue
        grp = [n]
        seen.add(n)
        for j in range(i + 1, len(names)):
            if names[j] not in seen and np.hypot(*(P[i] - P[j])) < RETAKE_UM:
                grp.append(names[j])
                seen.add(names[j])
        groups.append(grp)
    return groups


def orientations(positions, times=None):
    """Group captures into cuts by stage position, pick a rotation for each, and check the layout.

    positions: {name: (x_um, y_um)}; times: {name: datetime or None} (to pick the newest retake).

    1. Retakes: captures within RETAKE_UM of each other are one spot; the newest is kept
       (use=True) and the others are marked use=False, retake_of=<kept name>.
    2. The remaining spots are clustered with k-means into n / 4 cuts; each cut's center is
       the mean of its 4 scans. The direction from the center to a scan says which side of
       the cut it is on, and the rotation that puts the cut center on the LEFT of the image:
           rotation_ccw = (180 - angle) mod 360, snapped to 90 deg.
       (Verified against 8/8 manual rotations of A2_P1.)
    3. Checks; any problem is written to the 'flags' of the captures involved and returned
       in the folder-level list of warnings:
       - number of spots is a multiple of 4, and every cut has exactly 4 scans
       - the 4 scans of a cut get 4 different rotations (one per side)
       - each scan lies within MAX_ANGLE_OFF of a pure side
       - scan distances to the cut center are similar (within RADIUS_SPREAD of the median)
    Returns ({name: info}, [folder warnings]).
    """
    names = list(positions)
    out, keep, warnings = _retakes(positions, times)

    # 2. cuts
    K = np.array([positions[n] for n in keep], dtype=float)
    if len(keep) % SCANS_PER_CUT:
        warnings.append(f"{len(keep)} distinct spots is not a multiple of {SCANS_PER_CUT}")
    k = max(1, round(len(keep) / SCANS_PER_CUT))
    best = None
    for seed in range(20):  # k-means can land in a bad split; keep the tightest of several starts
        c, lab = kmeans2(K, k, minit="++", seed=seed)
        sse = sum(np.sum((K[lab == i] - c[i]) ** 2) for i in range(k))
        if best is None or sse < best[0]:
            best = (sse, c, lab)
    _, centers, labels = best
    # number cuts left-to-right by stage x so the numbering is stable
    order = np.argsort(centers[:, 0])
    relabel = {int(old): new for new, old in enumerate(order)}
    for n, (x, y), lab in zip(keep, K, labels):
        cx, cy = centers[lab]
        angle = math.degrees(math.atan2(y - cy, x - cx)) % 360
        exact = (180 - angle) % 360
        rot = int(round(exact / 90) % 4) * 90
        off = abs((exact - rot + 180) % 360 - 180)
        out[n].update(cut=relabel[int(lab)], dx=x - cx, dy=y - cy, angle=angle, exact=exact, rot=rot)
        if off > MAX_ANGLE_OFF:
            msg = f"{off:.0f} deg from a pure side; rotation uncertain"
            out[n]["flags"].append(msg)
            warnings.append(f"{n}: {msg}")
    # retakes inherit the cut and rotation of the capture they were replaced by
    for n in names:
        if not out[n]["use"]:
            ref = out[n]["retake_of"]
            kept = out[ref]
            cx = positions[ref][0] - kept["dx"]   # center of the kept capture's cut
            cy = positions[ref][1] - kept["dy"]
            x, y = positions[n]
            out[n].update(cut=kept["cut"], rot=kept["rot"], exact=kept["exact"], angle=kept["angle"],
                          dx=x - cx, dy=y - cy)

    # 3. per-cut checks
    for cut in range(k):
        members = [n for n in keep if out[n]["cut"] == cut]
        problems = []
        if len(members) != SCANS_PER_CUT:
            problems.append(f"has {len(members)} scans, expected {SCANS_PER_CUT}")
        rots = sorted(out[n]["rot"] for n in members)
        if len(set(rots)) != len(rots):
            problems.append(f"two scans on the same side (rotations {rots})")
        r = np.array([math.hypot(out[n]["dx"], out[n]["dy"]) for n in members])
        if len(r) and np.any(np.abs(r / np.median(r) - 1) > RADIUS_SPREAD):
            problems.append("scan distances to the center differ a lot (" +
                            ", ".join(f"{v:.0f}" for v in r) + " um)")
        for p in problems:
            warnings.append(f"cut {cut} ({', '.join(sorted(members))}): {p}")
            for n in members:
                out[n]["flags"].append(f"cut {cut} {p}")
    for n in names:
        out[n]["flags"] = "; ".join(out[n]["flags"])
    return out, warnings


def _retakes(positions, times):
    """({name: info}, names to use, warnings): the newest capture of each spot is used."""
    times = times or {}
    names = list(positions)
    P = np.array([positions[n] for n in names], dtype=float)
    out = {n: dict(cut=-1, dx=np.nan, dy=np.nan, angle=np.nan, exact=np.nan, rot=0,
                   use=True, retake_of="", flags=[]) for n in names}
    warnings, keep = [], []
    for grp in _retake_groups(names, P):
        if len(grp) > 1:
            newest = max(grp, key=lambda n: (times.get(n) or datetime.min, n))
            for n in grp:
                if n != newest:
                    out[n].update(use=False, retake_of=newest)
                    out[n]["flags"].append(f"retake of {newest} (older, not used)")
            warnings.append(f"retakes at one spot: {', '.join(sorted(grp))} -> using {newest}")
            keep.append(newest)
        else:
            keep.append(grp[0])
    return out, keep, warnings


def spots(positions, times=None):
    """The same as orientations() for separate places, such as a flat sample scanned here and there:
    nothing is turned and there are no cuts, but retakes are still recognised."""
    out, keep, warnings = _retakes(positions, times)
    cx, cy = np.mean([positions[n] for n in keep], axis=0)
    for n, (x, y) in positions.items():
        out[n].update(cut=0, dx=x - cx, dy=y - cy, angle=0.0, exact=0.0, flags="; ".join(out[n]["flags"]))
    return out, warnings


def rotate(a, deg):
    return np.ascontiguousarray(np.rot90(a, deg // 90))


def to8(a, lo, hi):
    return np.clip((a.astype(float) - lo) / (hi - lo) * 255, 0, 255).astype(np.uint8)


def display8(ch, name, ranges=None):
    return to8(ch, *(ranges or DISPLAY)[name])


def composite(green8, red8):
    return np.dstack([red8, green8, np.zeros_like(green8)])


def td8(a):
    lo, hi = np.percentile(a, [0.5, 99.5])
    return to8(a, lo, hi)


def count_rgy_pixels(rgb):
    """Port of old_scripts/count_rgy_pixel.ipynb (OpenCV HSV ranges) on an RGB image."""
    import cv2
    hsv = cv2.cvtColor(np.ascontiguousarray(rgb[..., ::-1]), cv2.COLOR_BGR2HSV)
    rng = lambda lo, hi: cv2.inRange(hsv, np.array(lo), np.array(hi))
    green = cv2.countNonZero(rng([40, 40, 40], [80, 255, 255]))
    red = cv2.countNonZero(cv2.bitwise_or(rng([0, 40, 40], [10, 255, 255]),
                                          rng([170, 40, 40], [180, 255, 255])))
    yellow = cv2.countNonZero(rng([20, 40, 40], [35, 255, 255]))
    return red, green, yellow
