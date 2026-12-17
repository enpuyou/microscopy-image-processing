"""Loading, orientation and image rendering shared by every engine."""
import glob
import itertools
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
    4. If there is a problem, a retake, or a cut whose scans weren't taken one after the other, the complete
       cuts are looked for first instead (_by_cuts). That is used if it puts more scans in complete cuts, or
       as many with fewer others taken in between.
    Returns ({name: info}, [folder warnings]).
    """
    out, warnings = _by_place(positions, times)
    if warnings or _between(out, times):
        found = _by_cuts(positions, times)
        if found:
            more = _complete(found[0]) - _complete(out)
            if more > 0 or more == 0 and _between(found[0], times) < _between(out, times):
                out, warnings = found
    return out, warnings + _on_top(out, positions, times)


def _between(out, times):
    """How many other scans were taken between the first and the last scan of each cut. 0: every cut in one go."""
    used = [n for n, o in out.items() if o["use"]]
    if not times or not all(times.get(n) for n in used):
        return 0
    rank = {n: i for i, n in enumerate(sorted(used, key=lambda n: times[n]))}
    cuts = {}
    for n in used:
        cuts.setdefault(out[n]["cut"], []).append(rank[n])
    return sum(max(r) - min(r) + 1 - len(r) for r in cuts.values())


def _on_top(out, positions, times):
    """Warnings for two cuts that can't be told apart for certain: one right on the other, which could also be
    the same cut scanned twice, or close together without the times that tell whose scan is whose."""
    cuts, timed = {}, bool(times) and all(times.get(n) for n in out)
    for n, o in out.items():
        if o["use"]:
            cuts.setdefault(o["cut"], []).append(n)
    P = {c: np.array([positions[n] for n in ns], dtype=float) for c, ns in cuts.items() if len(ns) == SCANS_PER_CUT}
    said = []
    for a, b in itertools.combinations(sorted(P), 2):
        apart = float(math.dist(P[a].mean(0), P[b].mean(0)))
        pairs = np.hypot(*(P[a][:, None] - P[b][None]).transpose(2, 0, 1)).min(1)
        if (pairs < RETAKE_UM).all():
            said.append(f"cut {a} and cut {b} lie on each other ({apart / 1000:.1f} mm apart): leave one out if it is the same cut scanned twice")
        elif not timed and apart < 2 * np.median(np.hypot(*(P[a] - P[a].mean(0)).T)):
            said.append(f"cut {a} and cut {b} overlap and the files have no times: check which scans belong together")
    return said


def _complete(out):
    """Number of scans in cuts that have one scan on each side."""
    n = 0
    for cut in {o["cut"] for o in out.values()}:
        m = [o for o in out.values() if o["cut"] == cut and o["use"]]
        n += len(m) if len(m) == SCANS_PER_CUT and not any("cut " in o["flags"] or "uncertain" in o["flags"] for o in m) else 0
    return n


def _by_place(positions, times):
    """Retakes by place first, then as many cuts as there are 4 scans."""
    out, keep, warnings = _retakes(positions, times)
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
    return _turn(positions, out, warnings, [([n for n, lab in zip(keep, labels) if lab == i], centers[i]) for i in range(k)])


def _cross(P, limit=20, spread=0.35):
    """Are these 4 places the 4 sides of one cut? (sum of squares around its center, radius) or None.
    Stricter than the checks of a whole folder, because many sets of 4 are tried."""
    c = P.mean(0)
    d = P - c
    r = np.hypot(*d.T)
    if np.any(np.abs(r / np.median(r) - 1) > spread):
        return None
    exact = (180 - np.degrees(np.arctan2(d[:, 1], d[:, 0]))) % 360
    side = np.round(exact / 90) % 4
    if len(set(side)) < 4 or np.any(np.abs((exact - side * 90 + 180) % 360 - 180) > limit):
        return None
    return float(np.sum(d ** 2)), float(np.median(r))


def _by_cuts(positions, times):
    """Look for the complete cuts first: sets of 4 scans that sit on the 4 sides of one center. That works
    where going by place doesn't: two cuts so close together that scans of one lie on scans of the other
    (they look like retakes), or one scan far from the rest. Same result as orientations(), or None."""
    names = list(positions)
    if not SCANS_PER_CUT <= len(names) <= 24:
        return None
    times = times or {}
    timed = all(times.get(n) for n in names)
    rank = {n: i for i, n in enumerate(sorted(names, key=lambda n: times[n]))} if timed else {}
    crosses = []
    for four in itertools.combinations(names, SCANS_PER_CUT):
        fit = _cross(np.array([positions[n] for n in four], dtype=float))
        if fit:     # the 4 scans of a cut are taken one after the other: others in between speak against it
            between = max(rank[n] for n in four) - min(rank[n] for n in four) - 3 if timed else 0
            crosses.append((fit[0] * (1 + between), fit[1], frozenset(four)))
    crosses = sorted(crosses, key=lambda c: (c[0], sorted(c[2])))[:60]
    best = (0, 0.0, [])

    def add(start, chosen, cost, taken):
        nonlocal best
        if (len(chosen), -cost) > (best[0], -best[1]):
            best = (len(chosen), cost, chosen)
        for i in range(start, len(crosses)):
            c, r, four = crosses[i]
            if not four & taken and all(abs(r / crosses[j][1] - 1) <= 0.35 for j in chosen):
                add(i + 1, chosen + [i], cost + c, taken | four)

    add(0, [], 0.0, frozenset())
    if not best[2]:
        return None
    cuts = [set(crosses[i][2]) for i in best[2]]
    rest = [n for n in names if not any(n in c for c in cuts)]
    out = {n: _blank() for n in names}
    warnings = []
    when = lambda n: (times.get(n) or datetime.min, n)
    at = lambda a, b: math.dist(positions[a], positions[b])
    for n in sorted(rest, key=when):        # a second scan of a side that is already there
        m = min((m for c in cuts for m in c), key=lambda m: at(n, m))
        if at(n, m) < RETAKE_UM:
            old, new = sorted((n, m), key=when)
            c = next(c for c in cuts if m in c)
            c.discard(m)
            c.add(new)
            for o in out.values():
                if o["retake_of"] == old:
                    o["retake_of"] = new
            out[old].update(use=False, retake_of=new)
            rest.remove(n)
    late, keep, _ = _retakes({n: positions[n] for n in rest}, times) if rest else ({}, [], [])
    out.update({n: o for n, o in late.items()})
    for new in dict.fromkeys(o["retake_of"] for o in out.values() if o["retake_of"]):
        old = [n for n in names if out[n]["retake_of"] == new]
        for n in old:
            out[n]["flags"] = [f"retake of {new} (older, not used)"]
        warnings.append(f"retakes at one spot: {', '.join(sorted(old + [new]))} -> using {new}")
    # what is left: scans near each other are a cut with scans missing, one alone stays alone
    wide = 3 * float(np.median([crosses[i][1] for i in best[2]]))
    groups = []
    for n in keep:
        near = [g for g in groups if any(at(n, m) < wide for m in g)]
        groups = [g for g in groups if g not in near] + [sum(near, []) + [n]]
    groups = [sorted(c) for c in cuts] + groups
    return _turn(positions, out, warnings, [(g, np.mean([positions[n] for n in g], axis=0)) for g in groups])


def _turn(positions, out, warnings, cuts):
    """Rotation of each scan from the side of its cut it is on, and the checks. cuts: [(names, center)]."""
    names = list(positions)
    cuts = sorted(cuts, key=lambda c: c[1][0])      # left to right by stage x, so the numbering is stable
    alone = {m[0] for m, _ in cuts if len(m) == 1 and len(cuts) > 1}
    which = {n: i for i, (m, _) in enumerate(cuts) for n in m}
    keep = [n for n in names if n in which]
    for n in keep:
        (x, y), (cx, cy) = positions[n], cuts[which[n]][1]
        if n in alone:
            far = min(math.dist(positions[n], positions[m]) for m in keep if m != n) / 1000
            msg = f"{far:.0f} mm from the other scans, so there is no cut to turn it by"
            out[n].update(cut=which[n], dx=0.0, dy=0.0, angle=0.0, exact=0.0, rot=0)
            out[n]["flags"].append(msg)
            warnings.append(f"{n}: {msg}")
            continue
        angle = math.degrees(math.atan2(y - cy, x - cx)) % 360
        exact = (180 - angle) % 360
        rot = int(round(exact / 90) % 4) * 90
        off = abs((exact - rot + 180) % 360 - 180)
        out[n].update(cut=which[n], dx=x - cx, dy=y - cy, angle=angle, exact=exact, rot=rot)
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
    for cut in range(len(cuts)):
        members = [n for n in keep if out[n]["cut"] == cut]
        if not members or members[0] in alone:
            continue
        problems = []
        if len(members) != SCANS_PER_CUT:
            problems.append(f"has {len(members)} scan{'s' if len(members) > 1 else ''}, expected {SCANS_PER_CUT}")
        rots = sorted(out[n]["rot"] for n in members)
        if len(set(rots)) != len(rots):
            problems.append(f"two scans on the same side (rotations {rots})")
        r = np.array([math.hypot(out[n]["dx"], out[n]["dy"]) for n in members])
        if len(r) > 1 and np.any(np.abs(r / np.median(r) - 1) > RADIUS_SPREAD):
            problems.append("scan distances to the center differ a lot (" +
                            ", ".join(f"{v:.0f}" for v in r) + " um)")
        for p in problems:
            warnings.append(f"cut {cut} ({', '.join(sorted(members))}): {p}")
            for n in members:
                out[n]["flags"].append(f"cut {cut} {p}")
    for n in names:
        out[n]["flags"] = "; ".join(out[n]["flags"])
    return out, warnings


def _blank():
    return dict(cut=-1, dx=np.nan, dy=np.nan, angle=np.nan, exact=np.nan, rot=0, use=True, retake_of="", flags=[])


def _retakes(positions, times):
    """({name: info}, names to use, warnings): the newest capture of each spot is used."""
    times = times or {}
    names = list(positions)
    P = np.array([positions[n] for n in names], dtype=float)
    out = {n: _blank() for n in names}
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
