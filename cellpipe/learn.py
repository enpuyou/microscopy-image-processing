"""Learning how the person on this Mac sets brightness and contrast on step 3, so the app can suggest it.

Nothing here changes an image. The app watches each choice on step 3 (a slider let go, Reset, an image looked at
and left as it was when the folder is marked checked) and, once its guesses have been close to those choices for a
while, offers a suggestion that is applied only with a click (app.py, /api/adjust with "suggested").

Two ways to guess, both run side by side, per experiment and channel, in slider steps relative to the standard range:
  A. the person's average correction (weighted mean of their choices);
  B. ridge regression from three measurements of the raw channel (background, brightest 0.1%, share of pixels above
     the standard black) to the chosen brightness and contrast, pulled toward A, so with few choices it says what A says.
Earlier experiments count as a head start, weighted by how alike they are (layout, red channel, detector gain and laser
power, scan dates). The guess for an image is made, and kept, before the person changes it.

When it suggests (the rule, chosen by simulation: docs/ideas/scripts/suggestion_rule.py, docs/ideas/learned-brightness.md):
  - Only warm guesses count: made from at least WARM of the person's choices (an earlier alike experiment's choices
    count at their weight). The first guesses, from one or two choices, say nothing about how well it has learned.
  - For each warm guess two gaps (in slider steps, the larger of brightness and contrast): from the guess to the
    person's choice, and from the standard to it (what leaving the image alone would have missed by).
  - On when, over the last WINDOW warm images (at least MIN), the middle guess gap is within the threshold AND at most
    USEFUL times the middle standard gap, which must be more than FLOOR: the guess must be right and worth more than
    doing nothing, so someone who keeps the standard, or sets images with no pattern, never gets suggestions.
  - Once on, it stays on until the middle guess gap is above OFF × the threshold, the guesses are no closer than the
    standard, or QUICK guesses in a row are that far (the person changed their mind). Hysteresis, so it doesn't flicker.
  - The threshold is the person's own scatter: over all their choices, the gap to the choice on the image that measures
    most nearly the same (the middle one, with at least PAIRS pairs), never below FLOOR steps (about the smallest change
    people see) and never above CAP.
Whichever method has the lower middle gap suggests.

Everything is kept in one JSON file next to the app's own config (never part of an update, see updates.KEEP), and
never leaves this Mac. Learning never runs while a folder is processed.
"""
import copy
import json
import math
import os
import threading
import time
from datetime import date

import numpy as np

FILE = "learned_brightness.json"
WARM = 3            # a guess counts on the line once it rests on this many choices (an earlier experiment's at their weight)
WINDOW = 6          # the rule looks at the middle of the last this many warm gaps
MIN = 3             # ... and needs at least this many before it can suggest
FLOOR = 5           # slider steps: a guess this close always counts as right (brightness 2% of the range)
CAP = 15            # ... and one further away never does, however much the person's own choices scatter
PAIRS = 3           # pairs of choices needed before their scatter is used instead of FLOOR
USEFUL = 0.5        # on only if the guesses miss by at most half of what leaving the standard misses by
OFF = 1.5           # once on, off when the middle gap rises above this many times the threshold
QUICK = 3           # ... or this many guesses in a row are that far (a change of mind shows sooner than in the middle)
RIDGE = 0.25        # how strongly B is pulled toward A (in images × measurement², the measurements are shares of the range)
PRIOR = 0.5         # an earlier experiment counts at most this much per image
ALIKE = 0.5         # an earlier experiment this alike (of PRIOR) lends its gap line as a head start
HALF_LIFE = 60      # days between scans after which an earlier experiment counts half
KEEP_IMAGES = 3000  # per experiment, the newest kept
CHANNELS = ("FITC", "TRITC")
METHODS = ("A", "B")

# On or off, in one place. Off: no suggestion is ever made. The app still learns while off (LEARN_WHEN_OFF), so
# suggestions are ready the moment the person turns them on; set it False to make Off stop learning as well.
ON_BY_DEFAULT = False   # until the person turns suggestions on in Settings
LEARN_WHEN_OFF = True

_lock = threading.Lock()


def learning(d):
    """Whether choices and guesses are recorded now."""
    return d["on"] or LEARN_WHEN_OFF


# ---------- slider steps, as on the page (web/app.js toBC / fromBC)

def steps(std, r):
    """[brightness, contrast] slider steps of range r against the standard range std."""
    (l0, h0), (lo, hi) = std, r
    c0, w0, c, w = (l0 + h0) / 2, h0 - l0, (lo + hi) / 2, max(1e-9, hi - lo)
    return [_round((c0 - c) / w0 * 250), _round(100 * math.log2(w0 / w))]


def to_range(std, b, k):
    """The range of slider steps b, k against std."""
    l0, h0 = std
    c0, w0 = (l0 + h0) / 2, h0 - l0
    c, w = c0 - b / 250 * w0, w0 / 2 ** (k / 100)
    lo, hi = _round(c - w / 2), _round(c + w / 2)
    return [lo, max(hi, lo + 10)]


def _round(x):
    """As JavaScript's Math.round, so the page and the app agree on every step."""
    return int(math.floor(x + 0.5))


def gap(a, b):
    """How far apart two [brightness, contrast] are, in slider steps."""
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


# ---------- what is measured of an image

def measure(a, std):
    """Background (5th percentile), top (99.9th percentile) and the share of pixels above the standard black of one raw
    channel, with the standard it was measured against."""
    a = np.asarray(a)
    low, top = np.percentile(a, [5, 99.9])
    return dict(low=round(float(low), 1), top=round(float(top), 1), share=round(float((a > std[0]).mean()), 5), std=list(std))


def _x(f):
    lo, hi = f["std"]
    w = max(1.0, hi - lo)
    return np.array([(f["low"] - lo) / w, (f["top"] - lo) / w, f["share"]], float)


# ---------- the two methods

def offset(rows):
    """A: the weighted mean choice, [brightness, contrast] (not rounded), or None without data."""
    w = np.array([r[2] for r in rows], float)
    if not len(rows) or w.sum() <= 0:
        return None
    y = np.array([r[1] for r in rows], float)
    return list(w @ y / w.sum())


def ridge(rows, x):
    """B: a linear fit from the measurements x to [brightness, contrast], pulled toward A: with few or alike images it
    gives A's answer. rows: [(measurements, choice, weight)]."""
    a = offset(rows)
    if a is None:
        return None
    X = np.array([r[0] for r in rows], float)
    y = np.array([r[1] for r in rows], float)
    w = np.array([r[2] for r in rows], float)
    m = w @ X / w.sum()
    Xc = X - m
    beta = np.linalg.solve(Xc.T @ (Xc * w[:, None]) + RIDGE * np.eye(X.shape[1]), Xc.T @ (w[:, None] * (y - a)))
    return list(np.array(a) + (np.asarray(x, float) - m) @ beta)


# ---------- how alike two experiments are

def alike(a, b):
    """How much a choice made under b counts for an image under a: 1 for the same, less the more they differ. a and b:
    {layout, red, gain, laser, scanned} (gain and laser per color, scanned as YYYY-MM-DD; any may be missing)."""
    w = 1.0
    if a.get("layout") and b.get("layout") and a["layout"] != b["layout"]:
        w *= 0.2
    if a.get("red") is not None and b.get("red") is not None and a["red"] != b["red"]:
        w *= 0.3
    for what, factor in (("gain", 0.0), ("laser", 0.5)):
        x, y = a.get(what) or {}, b.get(what) or {}
        if any(c in y and x[c] != y[c] for c in x):
            w *= factor
    d = _days(a.get("scanned"), b.get("scanned"))
    w *= 0.5 if d is None else 0.5 ** (d / HALF_LIFE)
    return w


def _days(a, b):
    try:
        return abs((date.fromisoformat(a[:10]) - date.fromisoformat(b[:10])).days)
    except (TypeError, ValueError):
        return None


# ---------- the file

def path(config_path):
    return os.path.join(os.path.dirname(os.path.abspath(config_path)), FILE)


def load(p):
    """What was learned, with "on": the person's own choice if they made one (set_on), else ON_BY_DEFAULT. A file of
    1.8.0 always held "on": true without anyone choosing it, so only an "on" marked as chosen is kept; its "on": false
    was always chosen."""
    try:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        if isinstance(d, dict) and isinstance(d.get("experiments"), dict):
            if not d.get("chosen") and d.get("on") is not False:
                d["on"] = ON_BY_DEFAULT
            return d
    except (OSError, ValueError):
        pass
    return {"on": ON_BY_DEFAULT, "experiments": {}}


def save(p, d):
    """Written beside it first, so the file is never half there."""
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1)
    os.replace(p + ".tmp", p)


def _exp(d, exp, about):
    e = d["experiments"].setdefault(exp, {"images": {}})
    e.update({k: v for k, v in about.items() if v is not None})
    return e


def _about(e, img=None):
    """What an image (or, without one, its experiment) was scanned with."""
    out = {k: e.get(k) for k in ("layout", "red", "gain", "laser", "scanned")}
    out.update({k: v for k, v in (img or {}).items() if k in ("gain", "laser", "scanned") and v})
    return out


# ---------- learning

def _rows(d, exp, ch, me, skip=None):
    """[(measurements, choice in steps, weight)] of every choice for channel ch, those of other experiments weighted by
    how alike they are to me."""
    out = []
    for k, e in d["experiments"].items():
        for key, im in e["images"].items():
            c, f = (im.get("chose") or {}).get(ch), (im.get("feat") or {}).get(ch)
            if not c or not f or (k == exp and key == skip):
                continue
            w = 1.0 if k == exp else PRIOR * alike(me, _about(e, im))
            if w > 0.005:
                out.append((_x(f), steps(c["std"], c["range"]), w))
    return out


def _guess(d, exp, key, ch, feat, me):
    rows = _rows(d, exp, ch, me, skip=key)
    if not rows:
        return None
    a, b = offset(rows), ridge(rows, _x(feat))
    clip = lambda v: [max(-100, min(100, _round(x))) for x in v]
    return {"A": clip(a), "B": clip(b), "std": feat["std"], "n": sum(1 for r in rows if r[2] == 1.0),
            "n_before": sum(1 for r in rows if r[2] < 1.0), "w": round(sum(r[2] for r in rows), 3), "at": _now()}


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def warm(g):
    """A guess made from enough choices to count on the line (guesses kept before 1.8.1 have no weight: their count)."""
    return g.get("w", g.get("n", 0) + PRIOR * g.get("n_before", 0)) >= WARM - 1e-9


def _choices(e, ch, method, only_warm=True):
    """[(gap of the guess, gap of the standard)] of every choice of one experiment and channel, oldest first."""
    out = []
    for im in e["images"].values():
        g, c = (im.get("guess") or {}).get(ch), (im.get("chose") or {}).get(ch)
        if g and c and g.get(method) is not None and (warm(g) or not only_warm):
            y = steps(g["std"], c["range"])
            out.append((im.get("seq", 0), (gap(g[method], y), gap([0, 0], y))))
    return [x for _, x in sorted(out, key=lambda t: t[0])]


def points(e, ch, method):
    """The warm points of one experiment and channel, oldest first: [(gap of the guess, gap of the standard)]."""
    return _choices(e, ch, method)


def gaps(e, ch, method, only_warm=True):
    """The gaps of the guesses of one experiment and channel, oldest first (only_warm=False: also the early ones)."""
    return [x for x, _ in _choices(e, ch, method, only_warm)]


def medians(series):
    """The middle of the last WINDOW, at each point."""
    return [float(np.median(series[max(0, i + 1 - WINDOW):i + 1])) for i in range(len(series))]


def nn_scatter(pts, closer_half=False, least=None):
    """The person's own scatter from [(measurements, choice)]: for each choice the image that measures most nearly the
    same, and the middle gap between the two choices over all those pairs (closer_half: the closer half only, as in
    1.8.0, which one identical pair could pull down to nothing). None with fewer than `least` pairs."""
    least = PAIRS if least is None else least
    if len(pts) < least + 1:
        return None
    pairs = []
    for i, (x, c) in enumerate(pts):
        j = min((j for j in range(len(pts)) if j != i), key=lambda j: (float(np.abs(pts[j][0] - x).sum()), j))
        pairs.append((float(np.abs(pts[j][0] - x).sum()), gap(c, pts[j][1])))
    pairs.sort()
    near = pairs[:max(least, len(pairs) // 2)] if closer_half else pairs
    return float(np.median([g for _, g in near]))


def scatter(d, exp, ch):
    """The person's own scatter in this experiment, in slider steps (nn_scatter), or None with too few choices. Two images
    that look the same to the measurements but got different settings show how precisely the person sets the sliders,
    so a guess can't be expected to be closer than that."""
    e = d["experiments"].get(exp) or {"images": {}}
    pts = []
    for im in sorted(e["images"].values(), key=lambda im: im.get("seq", 0)):
        c, f = (im.get("chose") or {}).get(ch), (im.get("feat") or {}).get(ch)
        if c and f:
            pts.append((_x(f), steps(c["std"], c["range"])))
    return nn_scatter(pts)


def threshold(d, exp, ch):
    """How close a guess must be to count as right: the person's scatter, between FLOOR and CAP."""
    s = scatter(d, exp, ch)
    return FLOOR if s is None else min(CAP, max(FLOOR, _round(s)))


def rule(points, t, window=None, least=None, off=None, useful=None, quick=None):
    """Whether it suggests, after each warm point [(gap of the guess, gap of the standard)], oldest first (see the top of
    this file). The other arguments are for trying other rules (docs/ideas/scripts/suggestion_rule.py)."""
    window, least = window or WINDOW, least or MIN
    off, useful, quick = off or OFF, useful or USEFUL, QUICK if quick is None else quick
    out, on = [], False
    for i in range(len(points)):
        w = points[max(0, i + 1 - window):i + 1]
        if len(w) < least:
            on = False
        else:
            m, z = float(np.median([p[0] for p in w])), float(np.median([p[1] for p in w]))
            far = quick and i + 1 >= quick and all(p[0] > off * t for p in points[i + 1 - quick:i + 1])
            on = (m <= off * t and m < z and not far) if on else (m <= t and m <= useful * z and z > FLOOR)
        out.append(on)
    return out


def _head_start(d, exp, ch, method):
    """The warm points of earlier experiments alike to this one, oldest first, as a head start for its line."""
    me = _about(d["experiments"].get(exp, {}))
    out = []
    for k, e in d["experiments"].items():
        if k != exp and alike(me, _about(e)) >= ALIKE:
            out += [(e.get("last", ""), x) for x in points(e, ch, method)[-WINDOW:]]
    return [x for _, x in sorted(out, key=lambda t: t[0])][-WINDOW:]


def line(d, exp, ch):
    """The gap line of one experiment and channel: for each method, its own warm gaps, the head start before them, the
    middle gaps of the guesses and of the standard now, and whether it would suggest; and which method is used."""
    e = d["experiments"].get(exp) or {"images": {}}
    t = threshold(d, exp, ch)
    out = {}
    for m in METHODS:
        own, before = points(e, ch, m), _head_start(d, exp, ch, m)
        series = before + own
        last = series[-WINDOW:]
        out[m] = dict(gaps=[g for g, _ in own], before=len(before), medians=medians([g for g, _ in series])[len(before):],
                      on=bool(series) and rule(series, t)[-1], cold=len(gaps(e, ch, m, False)) - len(own),
                      now=float(np.median([g for g, _ in last])) if last else None,
                      standard=float(np.median([z for _, z in last])) if last else None)
    best = min(METHODS, key=lambda m: (out[m]["now"] if out[m]["now"] is not None else 1e9, m))
    return dict(methods=out, method=best, on=out[best]["on"], threshold=t, scatter=scatter(d, exp, ch))


# ---------- what app.py calls

def guess(p, exp, about, key, feats, shown=True):
    """Make the guess for one image, before the person has changed it, and keep it. An image they already set keeps the
    guess made before that. feats: {channel: measure()}. shown=False: made for an image not on the screen (suggestions
    used for more captures), which therefore doesn't count as looked at and left until it is shown. Returns the guess
    per channel."""
    with _lock:
        d = load(p)
        if not learning(d):
            return None
        e = _exp(d, exp, about)
        im = e["images"].setdefault(key, {})
        im.update({k: about.get(k) for k in ("gain", "laser", "scanned") if about.get(k)})
        im["feat"] = {**(im.get("feat") or {}), **feats}
        if not im.get("chose") and not im.get("accepted"):
            me = _about(e, im)
            im["guess"] = {ch: g for ch, f in feats.items() if (g := _guess(d, exp, key, ch, f, me))}
        if shown:
            im.pop("unshown", None)
        elif not im.get("chose") and not im.get("seq"):
            im.setdefault("unshown", True)
        _trim(e)
        save(p, d)
        return copy.deepcopy(im.get("guess") or {})


def suggestion(p, exp, key, now):
    """What to suggest for one image: {channel: {method, brightness, contrast, range, from, before, gap}}, or None.
    now: the image's ranges now. Nothing when the line is off, the guess is the standard, or the person already chose."""
    d = load(p)
    e = d["experiments"].get(exp)
    im = (e or {}).get("images", {}).get(key)
    if not d["on"] or not im or im.get("chose") or im.get("accepted"):
        return None
    out = {}
    for ch, g in (im.get("guess") or {}).items():
        ln = line(d, exp, ch)
        m = ln["method"]
        if not ln["on"] or g.get(m) is None or ch not in now:
            continue
        b, k = g[m]
        if [b, k] == [0, 0] or [b, k] == steps(g["std"], now[ch]):
            continue
        out[ch] = dict(method=m, brightness=b, contrast=k, range=to_range(g["std"], b, k), standard=g["std"],
                       **{"from": g["n"]}, before=g["n_before"], gap=ln["methods"][m]["now"], threshold=ln["threshold"])
    return out or None


def record(p, exp, about, key, chose, kind, feats=None):
    """The person's choice for one image: chose {channel: (range, standard)}, kind "hand", "suggested" or "left" (looked
    at and left as it was). Without a guess made before, one is made now, from what was learned before this choice."""
    with _lock:
        d = load(p)
        if not learning(d):
            return
        e = _exp(d, exp, about)
        im = e["images"].setdefault(key, {})
        if kind == "left" and (im.get("chose") or im.get("accepted")):
            return              # set already, or taken from a suggestion and left: that says nothing new

        im.update({k: about.get(k) for k in ("gain", "laser", "scanned") if about.get(k)})
        if feats:
            im["feat"] = {**(im.get("feat") or {}), **feats}
        if not im.get("chose") and not im.get("guess") and im.get("feat"):
            me = _about(e, im)
            im["guess"] = {ch: g for ch, f in im["feat"].items() if (g := _guess(d, exp, key, ch, f, me))}
        got = {ch: {"range": list(r), "std": list(s)} for ch, (r, s) in chose.items() if ch in (im.get("feat") or {})}
        if kind == "suggested":
            # a suggestion accepted is the app's own value: it neither counts on the line nor is learned from, so
            # suggestions can't confirm themselves. Only a slider moved after it makes it the person's choice.
            im["accepted"], im["accepted_at"] = got, _now()
            im.pop("chose", None)
            _trim(e)
            save(p, d)
            return
        im["chose"] = got
        im["kind"], im["at"] = kind, _now()
        if "seq" not in im:
            e["seq"] = im["seq"] = e.get("seq", 0) + 1
        e["last"] = im["at"]
        _trim(e)
        save(p, d)


def unaccept(p, exp, key):
    """A suggestion taken for one image was undone: it is as if it had never been taken, so it can be suggested again
    (from the guess made before, which is kept)."""
    with _lock:
        d = load(p)
        im = ((d["experiments"].get(exp) or {}).get("images") or {}).get(key)
        if not im or not im.get("accepted"):
            return
        im.pop("accepted", None)
        im.pop("accepted_at", None)
        save(p, d)


def seen_but_not_set(p, exp):
    """The images of an experiment with a guess and no choice yet, that were shown."""
    e = load(p)["experiments"].get(exp) or {"images": {}}
    return [k for k, im in e["images"].items() if im.get("guess") and not im.get("chose") and not im.get("accepted") and not im.get("unshown")]


def _trim(e):
    if len(e["images"]) > KEEP_IMAGES:
        old = sorted(e["images"], key=lambda k: (e["images"][k].get("seq", 1e12), e["images"][k].get("at", "")))
        for k in old[:len(e["images"]) - KEEP_IMAGES]:
            del e["images"][k]


def status(p, exp):
    """For Settings: on or off, and per channel the gap line of this experiment and what it says."""
    d = load(p)
    e = d["experiments"].get(exp) or {"images": {}}
    chans = {}
    for ch in CHANNELS:
        n = sum(1 for im in e["images"].values() if (im.get("chose") or {}).get(ch))
        if not n and not any(ch in (im.get("feat") or {}) for im in e["images"].values()):
            continue
        ln = line(d, exp, ch)
        m = ln["methods"][ln["method"]]
        close = 0
        for x in reversed(m["gaps"]):
            if x > ln["threshold"]:
                break
            close += 1
        a = offset(_rows(d, exp, ch, _about(e)))
        chans[ch] = dict(choices=n, method=ln["method"], on=ln["on"], gaps=m["gaps"], medians=m["medians"], before=m["before"],
                         standard=a is not None and [_round(x) for x in a] == [0, 0],
                         close=close, now=m["now"], other={k: v["now"] for k, v in ln["methods"].items()},
                         threshold=ln["threshold"], scatter=ln["scatter"], nothing=m["standard"], cold=m["cold"])
    return dict(on=d["on"], file=p, channels=chans, window=WINDOW, least=MIN, warm=WARM, threshold=FLOOR, floor=FLOOR,
                cap=CAP, useful=USEFUL, off=OFF, quick=QUICK)


def set_on(p, on):
    """The person's choice in Settings, kept as chosen (see load)."""
    with _lock:
        d = load(p)
        d["on"], d["chosen"] = bool(on), True
        save(p, d)


def forget(p):
    """Everything learned goes; on or off stays."""
    with _lock:
        d = load(p)
        save(p, {"on": d["on"], **({"chosen": True} if d.get("chosen") else {}), "experiments": {}})
