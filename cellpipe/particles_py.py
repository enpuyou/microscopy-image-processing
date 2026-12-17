"""Pure-Python re-implementation of the Fiji steps in old_scripts/3_batch_analyze_capture_png.ijm:

    setAutoThreshold("Default dark"); Convert to Mask;
    Set Measurements: area centroid shape display;
    Analyze Particles size=0-Infinity circularity=0.00-1.00

Measurements follow ImageJ's definitions (pixel units, no calibration):
    Area      number of pixels in the particle (8-connected; holes excluded)
    X, Y      centroid of those pixels (pixel centers at +0.5)
    Circ.     4*pi*Area / Perimeter^2, capped at 1; Perimeter is ImageJ's
              traced-outline perimeter with its corner correction
    AR, Round major/minor axis of the fitted ellipse, and its inverse
    Solidity  Area / area of the convex hull of the outline
"""
import math

import numpy as np
import pandas as pd
from scipy import ndimage
from scipy.spatial import ConvexHull

COLUMNS = [" ", "Label", "Area", "X", "Y", "Circ.", "AR", "Round", "Solidity"]


# ---------------------------------------------------------------- threshold
def ij_default_level(hist):
    """ImageJ AutoThresholder.getThreshold(Method.Default, hist) on a 256-bin histogram.

    Port of ij/process/AutoThresholder.java (1.54p): bilevel shortcut, then
    defaultIsoData = cap the tallest bin at 1.5x the second tallest, then IJIsoData.
    """
    data = [int(x) for x in hist]
    nz = [i for i, c in enumerate(data) if c > 0]
    if len(nz) == 1:            # bilevel(), with bilevelSubractOne = true
        return nz[0] - 1
    if len(nz) == 2:
        return nz[1] - 1
    mode = max(range(len(data)), key=lambda i: (data[i], -i))  # first index of max
    second = max((c for i, c in enumerate(data) if i != mode), default=0)
    if data[mode] > 2 * second and second != 0:
        data[mode] = int(second * 1.5)
    n = len(data) - 1
    data[0] = 0
    data[n] = 0
    lo = 0
    while data[lo] == 0 and lo < n:
        lo += 1
    hi = n
    while data[hi] == 0 and hi > 0:
        hi -= 1
    if lo >= hi:
        return len(data) // 2
    d = np.array(data, dtype=float)
    idx = np.arange(len(d), dtype=float)
    moving = lo
    while True:
        s2 = d[lo:moving + 1].sum()
        s4 = d[moving + 1:hi + 1].sum()
        s1 = (idx[lo:moving + 1] * d[lo:moving + 1]).sum()
        s3 = (idx[moving + 1:hi + 1] * d[moving + 1:hi + 1]).sum()
        result = (s1 / s2 + s3 / s4) / 2.0   # Java: 0/0 -> NaN ends the loop
        moving += 1
        if not ((moving + 1) <= result and moving < hi - 1):
            break
    return int(math.floor(result + 0.5))


def _java_round(x):
    return int(math.floor(x + 0.5))


def threshold_mask(img):
    """setAutoThreshold("Default dark") + Convert to Mask, as ImageJ 1.54p does it.

    16-bit images are first converted to 8-bit over their min..max
    (TypeConverter.convertShortToByte), thresholded there, and the level is
    scaled back (ImageProcessor.scaleAndSetThreshold).
    Returns (mask, lower threshold in the image's own units). An image with one value everywhere,
    such as a dim channel that is black at the chosen display range, has no threshold: the mask is
    empty and the threshold is NaN.
    """
    img = np.asarray(img)
    if img.min() == img.max():   # nothing to tell apart (ImageJ would select every pixel)
        return np.zeros(img.shape, bool), float("nan")
    if img.dtype == np.uint8:
        level = ij_default_level(np.bincount(img.ravel(), minlength=256))
        lower = min(level + 1, 255)
        return img >= lower, float(lower)
    vmin, vmax = int(img.min()), int(img.max())
    scale = 256.0 / (vmax - vmin + 1)
    b8 = np.minimum(np.floor((img.astype(float) - vmin) * scale + 0.5), 255).astype(int)
    level = ij_default_level(np.bincount(b8.ravel(), minlength=256))
    lower8 = min(level + 1, 255)
    lower = _java_round(vmin + (lower8 / 255.0) * (vmax - vmin))
    return img >= lower, float(lower)


# ---------------------------------------------------------------- outline
def trace_outline(comp, sx, sy):
    """Outline polygon of one particle, as ImageJ's Wand traces it for Analyze Particles.

    Port of ij/gui/Wand.java autoOutline(..., THRESHOLDED_MODE | LEGACY_MODE):
    8-connected, starting at the particle's first pixel (sx, sy) in raster order.
    comp: 2D bool array of this particle. Returns vertex array of shape (n, 2) as (x, y).
    """
    H, W = comp.shape

    def inside(x, y):
        return 0 <= x < W and 0 <= y < H and comp[y, x]

    def inside_dir(x, y, d):
        d &= 3
        if d == 0:
            return inside(x, y)
        if d == 1:
            return inside(x, y - 1)
        if d == 2:
            return inside(x - 1, y - 1)
        return inside(x - 1, y)

    x = sx
    while inside(x, sy):          # walk right to the border of the first run
        x += 1
    # traceEdge(x, sy): pixel (x, sy) is outside, so start going down (direction 3)
    start_x, start_y, start_dir = x, sy + 1, 3
    x, y, direction = start_x, start_y, start_dir
    xs, ys = [], []
    while True:
        nd = direction + 1
        while True:
            if inside_dir(x, y, nd):
                break
            nd -= 1
            if nd < direction:
                break
        if nd != direction:
            xs.append(x)
            ys.append(y)
        m = nd & 3
        if m == 0:
            x += 1
        elif m == 1:
            y -= 1
        elif m == 2:
            x -= 1
        else:
            y += 1
        direction = nd
        if x == start_x and y == start_y and (direction & 3) == start_dir:
            break
    if xs[0] != x:
        xs.append(x)
        ys.append(y)
    return np.column_stack([xs, ys]).astype(float)


def traced_perimeter(v):
    """ImageJ PolygonRoi.getTracedPerimeter (corner-corrected)."""
    xp, yp = v[:, 0].astype(int), v[:, 1].astype(int)
    n = len(xp)
    if n < 4:
        return 0.0
    sumdx = sumdy = ncorners = 0
    dx1, dy1 = xp[0] - xp[-1], yp[0] - yp[-1]
    side1 = abs(dx1) + abs(dy1)
    corner = False
    for i in range(n):
        j = (i + 1) % n
        dx2, dy2 = xp[j] - xp[i], yp[j] - yp[i]
        sumdx += abs(dx1)
        sumdy += abs(dy1)
        side2 = abs(dx2) + abs(dy2)
        if side1 > 1 or not corner:
            corner = True
            ncorners += 1
        else:
            corner = False
        dx1, dy1, side1 = dx2, dy2, side2
    return sumdx + sumdy - ncorners * (2.0 - math.sqrt(2.0))


HALFPI = 1.5707963267949  # ImageJ EllipseFitter constant (not exactly pi/2; matters for symmetric particles)


def ellipse_major_minor(xs, ys):
    """Major and minor axis of ImageJ's best-fit ellipse (port of ij/process/EllipseFitter.java).

    xs, ys: integer pixel coordinates of the particle relative to its bounding box.
    """
    # Sums accumulated row by row in the same order as Java, so rounding (which can
    # flip a branch below for symmetric particles) is identical to ImageJ's.
    xs = np.asarray(xs, dtype=np.int64)
    ys = np.asarray(ys, dtype=np.int64)
    xsum = ysum = x2sum = y2sum = xysum = 0.0
    n = 0
    for y in range(int(ys.max()) + 1):
        row = xs[ys == y]
        bl = len(row)
        xl = int(row.sum())
        x2sum += float(int((row * row).sum()))
        xsum += xl
        ysum += bl * y
        xysum += float(xl) * float(y)
        y2sum += float(y) * float(y) * bl
        n += bl
    x2sum += 0.08333333 * n
    y2sum += 0.08333333 * n
    x1 = xsum / n
    y1 = ysum / n
    u20 = x2sum / n - (x1 * x1)
    u02 = y2sum / n - (y1 * y1)
    u11 = xysum / n - x1 * y1
    m4 = 4.0 * abs(u02 * u20 - u11 * u11)
    if m4 < 0.000001:
        m4 = 0.000001
    a11, a12, a22 = u02 / m4, u11 / m4, u20 / m4
    tmp = a11 - a22
    if tmp == 0.0:
        tmp = 0.000001
    theta = 0.5 * math.atan(2.0 * a12 / tmp)
    if theta < 0.0:
        theta += HALFPI
    if a12 > 0.0:
        theta += HALFPI
    elif a12 == 0.0:
        if a22 > a11:
            theta = 0.0
            a11, a22 = a22, a11
        elif a11 != a22:
            theta = HALFPI
    tmp = math.sin(theta)
    if tmp == 0.0:
        tmp = 0.000001
    z = a12 * math.cos(theta) / tmp
    major = math.sqrt(1.0 / abs(a22 + z))
    minor = math.sqrt(1.0 / abs(a11 - z))
    scale = math.sqrt(n / (math.pi * major * minor))
    major, minor = major * scale * 2.0, minor * scale * 2.0
    if major < minor:
        major, minor = minor, major
    return major, minor


# ---------------------------------------------------------------- analyze
def analyze_particles(mask, label="", min_size=0):
    """Analyze Particles on a binary mask. Returns a DataFrame like Fiji's Results table."""
    lab, n = ndimage.label(mask, structure=np.ones((3, 3), bool))  # 8-connected
    rows = []
    for sl_i, sl in enumerate(ndimage.find_objects(lab), start=1):
        if sl is None:
            continue
        y0, x0 = sl[0].start, sl[1].start
        comp = np.pad(lab[sl] == sl_i, 1)
        # ImageJ measures only the particle's own 8-connected pixels (holes and any
        # separate particle sitting inside a hole are excluded)
        ys, xs = np.nonzero(comp)
        area = len(xs)
        if area < min_size:
            continue
        fy = int(np.nonzero(comp.any(axis=1))[0][0])
        fx = int(np.nonzero(comp[fy])[0][0])
        v = trace_outline(comp, fx, fy)
        perim = traced_perimeter(v)
        circ = min(1.0, 4 * math.pi * area / perim ** 2) if perim > 0 else 0.0
        major, minor = ellipse_major_minor(xs - xs.min(), ys - ys.min())
        ar = major / minor if minor > 0 else 0.0
        try:
            hull_area = ConvexHull(v).volume
        except Exception:
            hull_area = float(area)
        rows.append({
            "Label": label,
            "Area": area,
            "X": xs.mean() + x0 - 1 + 0.5,
            "Y": ys.mean() + y0 - 1 + 0.5,
            "Circ.": circ,
            "AR": ar,
            "Round": 4.0 * area / (math.pi * major * major) if major > 0 else 0.0,
            "Solidity": area / hull_area if hull_area else float("nan"),
            "_order": (y0 + ys.min() - 1, x0 + xs[ys == ys.min()].min() - 1),
        })
    # ImageJ reports particles in raster-scan order of their first pixel
    rows.sort(key=lambda r: r.pop("_order"))
    df = pd.DataFrame(rows, columns=COLUMNS[1:])
    df.insert(0, " ", np.arange(1, len(df) + 1))
    return df.round(3)


def run(channel_img, label, min_size=0):
    mask, thr = threshold_mask(channel_img)
    return analyze_particles(mask, label, min_size), thr
