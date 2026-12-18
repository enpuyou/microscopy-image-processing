"""Colonies in a z-stack, traced through its slices: how large, how deep, how much of each is dead.

Where a colony ends is relative: where the green falls to a share (EDGE) of the brightest part nearby,
in all three directions. A fixed value would lose deep colonies, because light from deeper in the gel
arrives dimmer (ten times over a stack of 235 slices), and make bright ones look larger than dim ones.

 1. Per slice: smooth a little, take off the glow of the gel around (as in overview.stain).
 2. Stained: green or red above EDGE of its brightest part within REACH (single cells don't count for
    that), and well above the noise.
    Of that, red above one value counts as dead, the same value as in the single image of the same spot.
 3. Holes are filled: a dead or dim middle belongs to the colony around it. Parts that don't stand out from
    what is right beside them (BESIDE) are left out: gel that glows, up to its sharp rim, and haze.
 4. Pieces in neighboring slices that overlap are the same colony.
 5. Colonies under SMALLEST across are left out, and what is gone once everything narrower than CELL is
    taken off: single cells and specks, also when they line up.

Colonies that touch are found as one. One that reaches the first or last slice, or the side of the
image, is cut off: what is missing isn't known, so it is marked and not used in averages. A dim colony
close to one that is much brighter can be missed. Folds and edges of the gel that hold stain are found too;
they are long, which is reported, but nothing is left out for it.

For each stack, in <dest>/colonies/: <stack>.csv (one row per colony), .json (the same with the outlines,
for the app) and .jpg (every colony from above and from the side), and a summary in run_info.json.
"""
import json
import math
import os
from datetime import datetime

import cv2
import nd2
import numpy as np
import pandas as pd
from PIL import Image
from scipy import ndimage

from . import core, particles_py, survey, zstack

RULE = 1             # raise it when colonies are found differently
EDGE = 0.33
REACH = 45.0         # um, in a slice
REACH_DEPTH = 25.0   # um
CELL = 12.0          # um, anything narrower is a single cell
SMALLEST = 18.0      # um across, as a circle of the same area seen from above
NOISE = 5            # times the noise of one slice
SOLID = 0.4          # of its light is left when single cells are taken off
BESIDE = 0.6         # what is right beside a colony has less than this share of its brightness, glow included
FLOOR = 60 / 4095    # of the detector's range
OVERLAP = 0.3        # of the smaller piece
PIECE = 50.0         # um2, smallest piece of a colony in one slice
BLOCK = 8            # px, for the brightest part nearby
VIEW = 220           # px, the pictures of one colony
LONG = 2.0           # this many times as long as wide: perhaps a fold or an edge of the gel
COLUMNS = 8          # colonies side by side in the picture file
KEY = "colonies of "  # in a folder's adjustments, so processing it again finds them again
EDGES = (0.15, 0.7)  # what can be chosen


def _blur(a, s):
    return cv2.GaussianBlur(a, (0, 0), s)


def _flat(a, um):
    """(a channel without the glow around it, its noise, the glow)."""
    g = _blur(a.astype(np.float32), 1)
    k = max(1, round(25 / um))
    middle = lambda q: cv2.resize(ndimage.median_filter(q[k // 2::k, k // 2::k], size=15, mode="nearest"), g.shape[::-1])
    noise = middle(np.abs(g - np.roll(g, 4, 1))) * 1.4826 / 2 ** 0.5
    glow = middle(g)
    return g - glow, np.maximum(noise, np.median(noise)), glow


def _nearby(q, um, step):
    """The largest value within REACH, in the blocks of every slice."""
    r, rz = max(1, round(REACH / (BLOCK * um))), max(1, round(REACH_DEPTH / step))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    disc = yy ** 2 + xx ** 2 <= r * r
    return ndimage.maximum_filter1d(np.stack([ndimage.maximum_filter(a, footprint=disc) for a in q]), 2 * rz + 1, axis=0)


def _smooth_slices(v):
    """Average each slice with the two next to it (1:2:1), in place. Less noise, and nothing lost: at 10x
    one point of light is spread over more slices than that."""
    before = v[0].astype(np.float32)
    for z in range(len(v)):
        now = v[z].astype(np.float32)
        after = v[min(z + 1, len(v) - 1)]
        v[z] = (before + 2 * now + after) / 4
        before = now


def _without_cells(a, um):
    """A slice without what is narrower than CELL."""
    cell = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(3, round(CELL / um)),) * 2)
    return cv2.morphologyEx(_blur(a.astype(np.float32), 1), cv2.MORPH_OPEN, cell)


def _brightest(v, um):
    """The brightest part of every BLOCK x BLOCK px, per slice. Single cells are taken off first: one bright
    cell must not decide where the large dim colony next to it ends."""
    out = []
    for a in v:
        q = _without_cells(a, um)
        q = np.pad(q, ((0, -q.shape[0] % BLOCK), (0, -q.shape[1] % BLOCK)), mode="edge")
        out.append(q.reshape(q.shape[0] // BLOCK, BLOCK, -1, BLOCK).max((1, 3)))
    return np.stack(out)


def solid(v, corner, stain, um):
    """Is a colony still about as bright without its single cells? Cells and specks with their haze aren't,
    also when several touch. A bright cell in a large colony is too little of it to matter."""
    (z0, y0, x0), (n, h, w), pad = corner, v.shape, round(CELL / um) + 2
    a0, b0 = max(0, y0 - pad), max(0, x0 - pad)
    for a, *_ in stain:
        box = a[z0:z0 + n, a0:y0 + h + pad, b0:x0 + w + pad]
        at = np.s_[y0 - a0:y0 - a0 + h, x0 - b0:x0 - b0 + w]
        light = np.percentile(box[:, *at][v], 99)
        rest = np.concatenate([_without_cells(s, um)[at][m] for s, m in zip(box, v)])
        if light > 0 and np.percentile(rest, 99) >= SOLID * light:
            return True
    return False


def stands_out(m, channels, um):
    """The stained parts of one slice that are brighter than what is right beside them on (nearly) all
    sides. Glowing gel isn't: along its rim one side is dark and the other as bright as the rim.
    Other stained parts aren't counted as beside it. channels: [(slice as recorded, stained in it)]."""
    near, far = max(2, round(8 / um)), max(4, round(16 / um))
    k, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8, ltype=cv2.CV_32S)
    out = m.copy()
    for i in range(1, k):
        x, y, w, h, area = st[i]
        if area * um * um < PIECE:
            continue
        box = np.s_[max(0, y - far):y + h + far, max(0, x - far):x + w + far]
        me = lab[box] == i
        d = cv2.distanceTransform((~me).astype(np.uint8), cv2.DIST_L2, 3)
        ring = (d > near) & (d <= far) & (m[box] == 0)
        if ring.sum() > 20 and not any((mask[box] & me).any() and np.percentile(a[box][ring], 75) < BESIDE * np.median(a[box][me])
                                       for a, mask in channels):
            out[box][me] = 0
    return out


def red_level(a, display):
    """The value above which red counts as dead, picked as for a single image, on the brightest of all slices."""
    thr = particles_py.threshold_mask(core.to8(a, *display))[1]
    return None if thr is None or np.isnan(thr) else round(display[0] + thr * (display[1] - display[0]) / 255, 1)


class _Groups:
    def __init__(self):
        self.up = []

    def new(self):
        self.up.append(len(self.up))
        return len(self.up) - 1

    def top(self, i):
        while self.up[i] != i:
            self.up[i] = self.up[self.up[i]]
            i = self.up[i]
        return i

    def join(self, a, b):
        a, b = self.top(a), self.top(b)
        self.up[max(a, b)] = min(a, b)


def trace(masks, um):
    """Join the stained pieces of the slices. masks: one 2D mask per slice. Returns the colonies, each a
    list of (slice, x, y, mask of the piece), and the outline of every piece: {slice: [(piece, points)]}."""
    g, pieces, outlines, before = _Groups(), [], {}, None
    for z, m in enumerate(masks):
        n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8, ltype=cv2.CV_32S)
        ids = np.full(n, -1)
        for i in range(1, n):
            x, y, w, h, area = st[i]
            if area * um * um >= PIECE:
                ids[i] = g.new()
                pieces.append((z, int(x), int(y), lab[y:y + h, x:x + w] == i))
        now = ids[lab]
        if before is not None:
            both = (now >= 0) & (before >= 0)
            pairs, k = np.unique(np.stack([before[both], now[both]]), axis=1, return_counts=True)
            for (a, b), k in zip(pairs.T, k):
                if k >= OVERLAP * min(pieces[a][3].sum(), pieces[b][3].sum()):
                    g.join(a, b)
        before = now
        outlines[z] = []
        for i in ids[ids >= 0]:
            _, x, y, p = pieces[i]
            for c in cv2.findContours(p.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]:
                c = cv2.approxPolyDP(c, 0.6, True)[:, 0]
                outlines[z].append((int(i), (c + (x, y)).tolist()))
    out = {}
    for i, p in enumerate(pieces):
        out.setdefault(g.top(i), []).append((i, p))
    return list(out.values()), outlines


def _volume(ps):
    """The pieces of one colony as a 3D mask, and its corner (slice, y, x)."""
    z0, y0, x0 = min(p[0] for p in ps), min(p[2] for p in ps), min(p[1] for p in ps)
    v = np.zeros((max(p[0] for p in ps) - z0 + 1, max(p[2] + p[3].shape[0] for p in ps) - y0,
                  max(p[1] + p[3].shape[1] for p in ps) - x0), bool)
    for z, x, y, m in ps:
        v[z - z0, y - y0:y - y0 + m.shape[0], x - x0:x - x0 + m.shape[1]] |= m
    return v, (z0, y0, x0)


def describe(v, corner, dead, shape, um, step):
    """The numbers of one colony. v: its 3D mask, dead: which of it is dead (None without red),
    shape: of the whole stack."""
    (z0, y0, x0), (n, h, w) = corner, shape
    shadow = v.any(0)
    across = 2 * math.sqrt(shadow.sum() * um * um / math.pi)
    small, large = np.linalg.eigvalsh(np.cov(np.nonzero(shadow)) + np.eye(2) / 12)
    z, y, x = (float(c) for c in ndimage.center_of_mass(v))
    ends = z0 == 0 or z0 + v.shape[0] == n
    side = y0 == 0 or x0 == 0 or y0 + v.shape[1] == h or x0 + v.shape[2] == w
    r = dict(x_px=round(x + x0, 1), y_px=round(y + y0, 1), slice=round(z + z0) + 1, first_slice=z0 + 1, last_slice=z0 + v.shape[0],
             depth_from_um=round(z0 * step, 1), depth_to_um=round((z0 + v.shape[0] - 1) * step, 1), across_um=round(across, 1), length_to_width=round(math.sqrt(large / small), 1),
             volume_um3=round(float(v.sum()) * um * um * step), complete=not (ends or side),
             cut_off="" if not (ends or side) else "stack" if ends and not side else "image" if side and not ends else "both")
    if dead is not None:
        r["dead_pct"] = round(100 * float(dead.sum() / v.sum()), 1)
        r["dead_inside_pct"] = None
        if dead.sum() > 20 and r["complete"]:
            depth = ndimage.distance_transform_edt(np.pad(v, 1), sampling=(step, um, um))[1:-1, 1:-1, 1:-1]
            r["dead_inside_pct"] = round(100 * float((dead & (depth > np.median(depth[v]))).sum() / dead.sum()), 1)
    return r


def _views(green, red, red_cut, r, um, step):
    """One colony from above, in its middle slice, and from the side, at the same scale: one RGB picture,
    and how wide each half is in um. Brightness goes by the colony itself, so deep ones can be seen too."""
    n, h, w = green.shape
    tall = r["depth_to_um"] - r["depth_from_um"]
    box = max(1.8 * r["across_um"], 1.25 * tall, 60.0)
    to = (np.arange(VIEW) + 0.5) / VIEW * box - box / 2
    xs, ys, zs = r["x_px"] + to / um, r["y_px"] + to / um, r["slice"] - 1 + to / step
    cx, cy, cz = int(round(r["x_px"])), int(round(r["y_px"])), r["slice"] - 1
    x0, x1 = max(0, int(xs[0]) - 1), min(w, int(xs[-1]) + 2)
    halves = []
    for above in (True, False):
        first = ys if above else zs
        pick = lambda s: s[cz, :, x0:x1] if above else s[:, min(h - 1, cy), x0:x1]
        size = h if above else n
        out = (first < -0.5) | (first > size - 0.5), (xs < -0.5) | (xs > w - 0.5)
        grid = np.meshgrid(np.clip(first, 0, size - 1), np.clip(xs, 0, w - 1) - x0, indexing="ij")
        look = lambda s: ndimage.map_coordinates(np.asarray(pick(s), np.float32), grid, order=1)
        im = np.zeros((VIEW, VIEW, 3), np.float32)
        g = look(green)
        near = np.percentile(green[cz, max(0, cy - 12):cy + 13, max(0, cx - 12):cx + 13], 95)
        top = max(float(near), float(np.percentile(g, 98)), 1.0)
        im[..., 1] = g / top * 255
        if red is not None:
            im[..., 0] = (look(red) - 0.5 * red_cut) / (1.2 * red_cut) * 255
        im = im.clip(0, 255)
        im[out[0]] = im[:, out[1]] = 60           # beyond the stack: grey
        halves.append(im.astype(np.uint8))
    return np.hstack(halves), round(box, 1)


def measure(path, rotation, step, edge=EDGE, red_cut=None, red_display=(1000, 3100), progress=None):
    """Find the colonies of one stack. step: um of gel between slices. red_cut: dead above this, None picks
    it. Returns {colonies: rows, largest first; outlines: {slice: [[number, points]]}; views: pictures;
    boxes; red_cut}. Coordinates are in the turned image."""
    with nd2.ND2File(path) as f:
        names = [c.channel.name for c in f.metadata.channels]
        n, um = f.sizes["Z"], f.voxel_size().x
        top = 2 ** (f.attributes.bitsPerComponentSignificant or 12) - 1
        green = red = None
        noises, glows = {}, {}
        for z in range(n):
            a = np.asarray(f.read_frame(z))
            a = a.reshape((len(names),) + a.shape[-2:])
            for c in ("FITC", "TRITC"):
                if c not in names:
                    continue
                g, noise, glow = _flat(core.rotate(a[names.index(c)], rotation), um)
                if z == 0:
                    h, w = g.shape
                    v = np.empty((n, h, w), np.int16 if top < 2 ** 15 else np.float32)
                    green, red = (v, red) if c == "FITC" else (green, v)
                (green if c == "FITC" else red)[z] = g
                noises.setdefault(c, []).append(noise[::BLOCK, ::BLOCK].copy())
                glows.setdefault(c, []).append(glow[::BLOCK, ::BLOCK].copy())
            if progress:
                progress(z + 1, n)
    if red is not None and red_cut is None:
        red_cut = red_level(red.max(0), red_display) or red_display[0]
    disc = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    stain, whole = [], np.zeros(green.shape, bool)
    for c, v in (("FITC", green), ("TRITC", red)):
        if v is None:
            continue
        if step < 5:
            _smooth_slices(v)
        near = _nearby(_brightest(v, um), um, step)
        m = np.empty(v.shape, bool)
        for z in range(n):
            m[z] = v[z] > np.maximum(edge * cv2.resize(near[z], (w, h)), np.maximum(NOISE * cv2.resize(noises[c][z], (w, h)), FLOOR * top))
        stain.append((v, m, glows[c]))
        whole |= m

    def stained():
        for z, m in enumerate(whole):
            m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, disc)
            around = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]
            m = cv2.drawContours(np.zeros_like(m), around, -1, 1, cv2.FILLED)          # fills the holes
            m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
            yield stands_out(m, [(v[z] + cv2.resize(glow[z], (w, h)), s[z]) for v, s, glow in stain], um)

    found, outlines = trace(stained(), um)
    rows = []
    for ps in found:
        if len({p[0] for _, p in ps}) < 2:         # in one slice only: noise, or a speck
            continue
        v, c = _volume([p for _, p in ps])
        if 2 * math.sqrt(v.any(0).sum() * um * um / math.pi) < SMALLEST:
            continue
        box = tuple(slice(a, a + s) for a, s in zip(c, v.shape))
        if not solid(v, c, stain, um):
            continue
        dead = None if red is None else v & (red[box] > red_cut)
        rows.append((describe(v, c, dead, green.shape, um, step), [i for i, _ in ps]))
    rows.sort(key=lambda r: -r[0]["across_um"])
    number = {i: k for k, (_, ids) in enumerate(rows, 1) for i in ids}
    views = [_views(green, red, red_cut, r, um, step) for r, _ in rows]
    return dict(colonies=[dict(colony=k, **r) for k, (r, _) in enumerate(rows, 1)], red_cut=red_cut, um=um,
                outlines={z: [[number[i], p] for i, p in ps if i in number] for z, ps in outlines.items()},
                size=[w, h], views=[v for v, _ in views], boxes=[b for _, b in views])


def _summary(m, edge):
    """What run_info.json keeps. Typical values are of the complete colonies only."""
    whole = [r for r in m["colonies"] if r["complete"]]
    mid = lambda k: round(float(np.median([r[k] for r in whole])), 1) if whole and k in whole[0] else None
    return dict(n=len(m["colonies"]), complete=len(whole), long=sum(r["length_to_width"] >= LONG for r in m["colonies"]), across_um=mid("across_um"), dead_pct=mid("dead_pct"),
                edge=edge, red_cut=m["red_cut"], rule=RULE, made=datetime.now().isoformat(timespec="seconds"))


def save(dest, folder, file, m):
    """Write one stack's colonies."""
    home = os.path.join(dest, "colonies")
    os.makedirs(home, exist_ok=True)
    at = lambda end: os.path.join(home, file + end)
    columns = list(m["colonies"][0]) if m["colonies"] else ["colony", "across_um", "volume_um3", "complete"]
    t = pd.DataFrame(m["colonies"], columns=columns)
    t.insert(0, "stack", file)
    t.insert(0, "folder", folder)
    zstack._replace(at(".csv"), lambda p: t.to_csv(p, index=False))

    def write(p):
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(dict(colonies=m["colonies"], outlines=m["outlines"], boxes=m["boxes"], size=m["size"], columns=COLUMNS),
                      fh, separators=(",", ":"))
    zstack._replace(at(".json"), write)
    if m["views"]:
        v = m["views"] + [np.zeros_like(m["views"][0])] * (-len(m["views"]) % COLUMNS)
        sheet = np.vstack([np.hstack(v[i:i + COLUMNS]) for i in range(0, len(v), COLUMNS)])
        zstack._replace(at(".jpg"), lambda p: Image.fromarray(sheet).save(p, "JPEG", quality=88))
    elif os.path.exists(at(".jpg")):
        os.remove(at(".jpg"))


def add_to_folder(src, dest, edges, progress=None):
    """Find the colonies in stacks of a processed folder. edges: {stack: edge}. A stack that can't be done
    gets an "error" and stops nothing. Returns {stack: edge} of those that could."""
    from .pipeline import _write_info
    with open(os.path.join(dest, "run_info.json")) as fh:
        info = json.load(fh)
    summary = pd.read_csv(os.path.join(dest, "summary.csv")).set_index("file")
    done = {}
    for e in info.get("zstacks") or []:
        if e["file"] not in edges or e.get("error"):
            continue
        edge = edges[e["file"]]
        try:
            path = os.path.join(src, e["source"][0])
            if zstack.signature(path) != list(e["source"]):
                raise ValueError("The scan has changed. Process the folder again.")
            scan = survey.read(path)
            display = info["settings"]["display"].get("TRITC") or (1000, 3100)
            # dead has to mean the same as in the single image of this spot
            cut = summary["red_threshold"].get(e["like"]) if e.get("like") and "red_threshold" in summary else None
            m = measure(path, e["rotation_ccw_deg"], (e["step_um"] or 1) * zstack.depth_factor(scan.get("na"), scan.get("immersion")),
                        edge, None if cut is None or np.isnan(cut) else float(cut), display,
                        progress and (lambda d, t, n=e["file"][4:]: progress(n, d, t)))
            save(dest, info["folder"], e["file"], m)
            e["colonies"] = _summary(m, edge)
            done[e["file"]] = edge
        except Exception as err:
            e["colonies"] = dict(error=f"{err}" or type(err).__name__, edge=edge)
    info.update(edited=datetime.now().isoformat(timespec="seconds"), edits=info.get("edits", 0) + 1)
    _write_info(dest, info)
    return done


def chosen(adjustments):
    """{stack: edge} of the stacks whose colonies were found before, from a folder's adjustments."""
    return {k[len(KEY):]: v["edge"] for k, v in (adjustments or {}).items() if k.startswith(KEY)}
