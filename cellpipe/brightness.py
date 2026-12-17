"""One brightness range for a whole experiment without a red channel, suggested from its images.

The same range is used for every image. What counts as stained is either picked for each image on the
image as shown (Fiji's method, the default, as for red + green scans), or set by the user on step 1 as a
share of the range, the same for every image. Black has to be above the background: an image with few
cells has nothing else to separate, so with a lower black Fiji's cutoff would pick up the noise.
"""
import math

import numpy as np
from scipy import ndimage

from . import core

TILE = 32
MOST = 90        # black is above the background of this % of the images
SMALLEST = 10    # suggested smallest colony, px: the dim edge of a colony breaks up into specks of a few pixels.
                 # In JZ2_019 leaving those out cuts the counts 3 to 75 times and the area by 5 to 17%
BRIGHT = 75      # full color is where the brightest parts of this % of the images end


def background(a):
    """The top of the background: the 99.9th percentile of the darker half of the image (by tiles),
    so cells don't count, but noise and haze do."""
    h, w = (max(1, s // TILE) * TILE for s in a.shape)
    if h > a.shape[0] or w > a.shape[1]:
        return float(np.percentile(a, 50))
    t = a[:h, :w].reshape(h // TILE, TILE, w // TILE, TILE).swapaxes(1, 2).reshape(-1, TILE * TILE)
    mean = t.mean(axis=1)
    return float(np.percentile(t[mean <= np.median(mean)], 99.9))


def measure(a):
    """What is needed of one image: background, top (99.9th percentile) and, to get the stained
    area at any black point without reading it again, how many pixels have each value."""
    counts = np.bincount(a.ravel())
    return dict(background=background(a), top=float(np.percentile(a, 99.9)), counts=counts)


def stained(m, black):
    """% of the image brighter than black."""
    c = m["counts"]
    return 100 * float(c[max(0, int(black) + 1):].sum()) / float(c.sum())


def cutoff(display, share=0):
    """The brightness above which a pixel counts, when the user set the level: share % of the way from
    black to full. 0: everything above black."""
    lo, hi = display
    return max(0, round(lo + share / 100 * (hi - lo), 1))


def mask(a, black, smallest=1):
    """The pixels that count as stained, without pieces smaller than smallest."""
    m = a > black
    lab, _ = ndimage.label(m, np.ones((3, 3)))
    return m & (np.bincount(lab.ravel()) >= smallest)[lab]


def suggest(ms):
    """[black, full] for a list of measured images."""
    lo = math.ceil(np.percentile([m["background"] for m in ms], MOST) / 10) * 10
    hi = math.ceil(np.percentile([m["top"] for m in ms], BRIGHT) / 100) * 100
    return [lo, max(hi, lo + 100)]


def examples(ms):
    """[(what it shows, key)] for {key: measured image}: the ones to look at when choosing a range."""
    out = []
    left = dict(ms)
    mid = float(np.median([m["top"] for m in ms.values()]))
    for label, rank in (("Dimmest", lambda m: m["top"]), ("Most background", lambda m: -m["background"]),
                        ("Brightest", lambda m: (-m["top"], -stained(m, m["background"]))), ("Typical", lambda m: abs(m["top"] - mid))):
        if left:
            k = min(left, key=lambda k: rank(left[k]))
            out.append((label, k))
            del left[k]
    return [out[i] for i in (0, 1, 3, 2) if i < len(out)]


def suggest_for(paths):
    """The range for these files, for the command line."""
    return suggest([measure(core.load(p)[0]["FITC"]) for p in paths])
