"""The stitched overview of a sample (a "Large Image"), and where the other scans were taken on it.

Only for looking: nothing is counted on an overview. Places come from the stage position and the
pixel size the microscope wrote into each file. The position of a stitched image is its middle.
"""
import io

import numpy as np
from PIL import Image
from scipy import ndimage

from . import core, survey

VERSION = 1        # of the pictures: raise it when they are made differently
WIDE = 1800        # px, the pictures for the page
SLACK = 0.1        # mm. Places are about this exact, so less than this outside the overview is not reported
COLOR = {"FITC": (0.15, 1, 0.25), "TRITC": (1, 0.2, 0.15)}


def place(scan, over):
    """Where a scan lies on an overview, in mm from its top left corner: middle (x, y), width, height
    and out: 0 inside, 1 partly outside, 2 outside. Stage x is mirrored in the images, stage y is not."""
    W, H = (over[k] * over["um"] / 1000 for k in ("width", "height"))
    w, h = (scan[k] * scan["um"] / 1000 for k in ("width", "height"))
    x, y = W / 2 - (scan["x"] - over["x"]) / 1000, H / 2 + (scan["y"] - over["y"]) / 1000
    past = max(w / 2 - x, x + w / 2 - W, h / 2 - y, y + h / 2 - H)      # how far the furthest side is outside
    gone = x + w / 2 <= 0 or x - w / 2 >= W or y + h / 2 <= 0 or y - h / 2 >= H
    return dict(x=round(x, 3), y=round(y, 3), w=round(w, 3), h=round(h, 3), out=2 if gone else 1 if past > SLACK else 0)


def find(folder, ignore=()):
    """The overviews of a folder with the place of every image and z-stack on them, the one that shows
    the most images first."""
    ims = {n: m for n, m in survey.files(folder).items() if n not in ignore}
    rows = []
    for n, o in ims.items():
        if o["kind"] != "large" or not o["um"]:
            continue
        ps = [dict(file=s, stack=m["kind"] == "stack", **place(m, o)) for s, m in ims.items() if m["kind"] in ("image", "stack")]
        rows.append(dict(file=n, w=round(o["width"] * o["um"] / 1000, 3), h=round(o["height"] * o["um"] / 1000, 3),
                         channels=o["channels"], places=ps))
    return sorted(rows, key=lambda r: (-sum(not p["out"] for p in r["places"] if not p["stack"]),
                                       -sum(not p["out"] for p in r["places"]), core.natural_key(r["file"])))


def stain(a, um):
    """0 to 1: how far a channel stands out from what is around it. The gel itself glows, unevenly, so
    the middle value of the surroundings (about 0.8 mm) is taken off, and a spot has to be well above
    the noise there (how much pixels next to each other differ, which colonies hardly change)."""
    a = ndimage.gaussian_filter(a.astype(np.float32), 1)
    k = max(1, int(round(50 / um)))

    def middle(q):
        m = ndimage.median_filter(q[k // 2::k, k // 2::k], size=15, mode="nearest")
        return np.asarray(Image.fromarray(m).resize(a.shape[::-1], Image.BILINEAR))

    noise = middle(np.abs(a - np.roll(a, 4, 1))) * 1.4826 / 2 ** 0.5
    a = a - middle(a)
    lo = np.maximum(6 * np.maximum(noise, np.median(noise)), 1)
    hi = max(float(np.percentile(a[::4, ::4], 99.8)), 2 * float(np.median(lo)))
    return np.clip((a - lo) / hi, 0, 1) ** 0.6


def pictures(path, colors=("FITC", "TRITC"), wide=WIDE):
    """{'plain': jpeg, 'color': jpeg}: the brightfield, and the same with the stains over it. Only
    'color' if there is no brightfield, only 'plain' if there is no stain."""
    ch, _, um, _, _ = core.load(path)
    k = next(iter(ch.values())).shape[1] // (wide * 3 // 2)      # more detail than is shown only costs time
    if k > 1:
        mean = lambda a: a[:a.shape[0] // k * k, :a.shape[1] // k * k].reshape(a.shape[0] // k, k, -1, k).mean((1, 3), dtype=np.float32)
        ch, um = {c: mean(a) for c, a in ch.items()}, um * k
    h, w = next(iter(ch.values())).shape
    size = (min(wide, w), max(1, round(h * min(wide, w) / w)))
    small = lambda a: np.asarray(Image.fromarray(a).resize(size, Image.BOX if w > wide else Image.NEAREST), np.float32)
    base, out = None, {}
    if "TD" in ch:
        td = ch["TD"][::4, ::4]
        lo, hi = np.percentile(td[td > 0] if (td > 0).any() else td, (1, 99))      # 0: the empty corners of a stitched image
        base = small(np.clip((ch["TD"].astype(np.float32) - lo) / max(hi - lo, 1), 0, 1) * 215)
        out["plain"] = np.repeat(base[..., None], 3, 2)
    have = [c for c in colors if c in ch]
    if have:
        rgb = np.zeros((size[1], size[0], 3), np.float32) if base is None else np.repeat(base[..., None], 3, 2)
        grow = max(1, w // size[0]) | 1          # a colony of a few pixels stays visible when the picture is made smaller
        for c in have:
            a = small(ndimage.maximum_filter(stain(ch[c], um), grow))[..., None]
            rgb = rgb * (1 - a) + a * 255 * np.array(COLOR.get(c, (1, 1, 1)), np.float32)
        out["color"] = rgb
    r = {}
    for k, a in out.items():
        b = io.BytesIO()
        Image.fromarray(a.clip(0, 255).astype(np.uint8)).save(b, "JPEG", quality=86)
        r[k] = b.getvalue()
    return r
