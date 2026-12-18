"""Simulation: when should brightness suggestions turn on? (cellpipe/learn.py, README "Brightness suggestions")

Synthetic people set brightness and contrast (slider steps) on synthetic images; the app guesses each image before the
choice (methods A and B of learn.py), and a rule decides whether it suggests. Measured per rule and kind of person:
  on after   images until suggestions turn on (median and 90th percentile; "never" if not within the run)
  on share   share of images with a suggestion shown (for random people and standard keepers this must be ~0)
  precision  share of shown suggestions within the threshold of the person's choice
  off after  images after a change of mind until suggestions stop
Deterministic (fixed seeds). From the project folder:  .venv/bin/python tests/suggestion_sim.py
A few rules only: add their first words (old C1 C2 C3 chosen). A person's real choices played back:
  .venv/bin/python tests/suggestion_sim.py replay docs/ideas/owner_learned_example.json
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
from cellpipe import learn  # noqa: E402

N = 40                 # images per person


def images(rng, n=N):
    """Measurements as learn._x gives them: background, top and share above black, as shares of the standard range."""
    top = rng.uniform(0.2, 1.2, n)
    return np.c_[rng.uniform(-0.2, 0.05, n), top, np.clip(0.012 * top + rng.normal(0, 0.002, n), 0, 1)]


def person(kind, rng, X):
    n = len(X)
    e = lambda s: rng.normal(0, s, (n, 2))
    if kind.startswith("offset"):
        s = float(kind.split()[1])
        y = np.array([15, 5]) + e(s)
    elif kind == "image":
        y = np.c_[30 - 25 * X[:, 1], np.full(n, 5.0)] + e(3)
    elif kind == "random":
        y = rng.uniform(-40, 40, (n, 2))
    elif kind == "random small":
        y = rng.uniform(-12, 12, (n, 2))
    elif kind == "standard":
        y = np.where(rng.random((n, 1)) < 0.8, 0, rng.normal(0, 4, (n, 2)))
    elif kind == "settling":
        y = np.array([15, 5]) + np.where(np.arange(n)[:, None] < 3, e(12), e(3))
    elif kind == "change":
        y = np.where(np.arange(n)[:, None] < n // 2, [15, 5], [-10, -5]) + e(3)
    return np.clip(np.round(y), -100, 100).astype(int).tolist()


# ---------- rules: given the history, is it on now?

def old_rule(hist):
    """As in 1.8.0: every gap, running median of the last 10 within the threshold for 5 images in a row; threshold the
    middle of the closer half of nearest-neighbour pairs (at least 3), between 5 and 15."""
    s = learn.nn_scatter([(h["x"], h["y"]) for h in hist], closer_half=True, least=3)
    t = 5 if s is None else min(15, max(5, learn._round(s)))
    best = None
    for m in "AB":
        g = [h["gap"][m] for h in hist if h["gap"]]
        med = [float(np.median(g[max(0, i - 9):i + 1])) for i in range(len(g))]
        on = len(med) >= 5 and all(v <= t for v in med[-5:])
        now = med[-1] if med else 1e9
        if best is None or now < best[0]:
            best = (now, m, on)
    return best[2], best[1], t


def new_rule(**kw):
    def r(hist):
        s = learn.nn_scatter([(h["x"], h["y"]) for h in hist], least=kw.get("pairs", learn.PAIRS))
        t = learn.FLOOR if s is None else min(learn.CAP, max(learn.FLOOR, learn._round(s)))
        best = None
        for m in "AB":
            pts = [(h["gap"][m], max(map(abs, h["y"]))) for h in hist if h["gap"] and h["n"] >= kw.get("warm", learn.WARM)]
            ons = learn.rule(pts, t, kw.get("window"), kw.get("least"), kw.get("off"), kw.get("useful"), kw.get("quick"))
            g = [p[0] for p in pts][-(kw.get("window") or learn.WINDOW):]
            now = float(np.median(g)) if g else 1e9
            if best is None or now < best[0]:
                best = (now, m, bool(ons and ons[-1]))
        return best[2], best[1], t
    return r


def run(rule, kind, seed):
    rng = np.random.default_rng(seed)
    X = images(rng)
    Y = person(kind, rng, X)
    hist, out = [], []
    for i in range(N):
        on, m, t = rule(hist) if hist else (False, "A", 5)
        rows = [(h["x"], h["y"], 1.0) for h in hist]
        g = None
        if rows:
            ga = [max(-100, min(100, learn._round(v))) for v in learn.offset(rows)]
            gb = [max(-100, min(100, learn._round(v))) for v in learn.ridge(rows, X[i])]
            g = {"A": ga, "B": gb}
        shown = on and g is not None and g[m] != [0, 0]
        out.append(dict(on=on, shown=shown, hit=shown and learn.gap(g[m], Y[i]) <= t))
        hist.append(dict(x=X[i], y=Y[i], n=len(rows), gap=g and {k: learn.gap(v, Y[i]) for k, v in g.items()}))
    return out


KINDS = ["offset 2", "offset 4", "offset 8", "settling", "image", "random", "random small", "standard", "change"]
RULES = {
    "old (1.8.0: last 10, 5 in a row, closer-half scatter)": old_rule,
    "C1 warm only, last 6, >=4, all-pairs scatter, standard >5 off": new_rule(least=4, useful=1e9, off=1.0, quick=0),
    "C2 = C1 + guess at most half the standard gap + off at 1.5t": new_rule(least=4, quick=0),
    "C3 = C2 with warm 2, >=3": new_rule(warm=2, least=3, quick=0),
    "chosen = C2 with >=3 + off after 3 far in a row": new_rule(),
}


def table(rules=RULES, kinds=KINDS, seeds=range(200)):
    res = {}
    for name, rule in rules.items():
        for kind in kinds:
            runs = [run(rule, kind, s) for s in seeds]
            first = [next((i + 1 for i, r in enumerate(x) if r["shown"]), None) for x in runs]
            got = sorted(f for f in first if f)
            shown = sum(r["shown"] for x in runs for r in x)
            hits = sum(r["hit"] for x in runs for r in x)
            row = dict(median=float(np.median(got)) if got else None, p90=float(np.percentile(got, 90)) if got else None,
                       never=sum(f is None for f in first) / len(first), share=shown / (len(runs) * N),
                       precision=hits / shown if shown else None)
            if kind == "change":
                # after the switch at N/2: images until no suggestion is shown, and how many shown after it are wrong
                offs = [next((i - N // 2 + 1 for i in range(N // 2, N) if not x[i]["shown"]), None) for x in runs]
                row["off"] = float(np.median([o for o in offs if o is not None])) if any(o is not None for o in offs) else None
                row["wrong_after"] = sum(1 for x in runs for r in x[N // 2:] if r["shown"] and not r["hit"]) / len(runs)
            res[name, kind] = row
    return res


def replay(path):
    """A real learned_brightness.json, played back choice by choice: for each experiment and color, after which choice
    the old and the new rule would first suggest (None: not yet). Uses the guesses the app really made."""
    import copy
    import json
    with open(path) as fh:
        d = json.load(fh)
    out = {}
    for exp, e in d["experiments"].items():
        order = sorted(e["images"], key=lambda k: e["images"][k].get("seq", 0))
        for ch in learn.CHANNELS:
            first = {"old": None, "new": None}
            for k in range(1, len(order) + 1):
                part = copy.deepcopy(d)
                part["experiments"][exp]["images"] = {key: e["images"][key] for key in order[:k]}
                pe = part["experiments"][exp]
                s = learn.nn_scatter([(learn._x(im["feat"][ch]), learn.steps(im["chose"][ch]["std"], im["chose"][ch]["range"]))
                                      for im in pe["images"].values() if ch in (im.get("chose") or {})], closer_half=True, least=3)
                t = 5 if s is None else min(15, max(5, learn._round(s)))
                old = []
                for m in "AB":
                    g = learn.gaps(pe, ch, m, only_warm=False)
                    med = [float(np.median(g[max(0, i - 9):i + 1])) for i in range(len(g))]
                    old.append((med[-1] if med else 1e9, len(med) >= 5 and all(v <= t for v in med[-5:])))
                if first["old"] is None and min(old)[1]:
                    first["old"] = k
                if first["new"] is None and learn.line(part, exp, ch)["on"]:
                    first["new"] = k
            ln = learn.line(d, exp, ch)
            out[exp, ch] = dict(first, threshold=ln["threshold"], gaps=ln["methods"][ln["method"]]["gaps"],
                                standard=ln["methods"][ln["method"]]["standard"])
    return out


if __name__ == "__main__":
    if sys.argv[1:2] == ["replay"]:
        for k, v in replay(sys.argv[2]).items():
            print(k[1], v)
        sys.exit()
    if len(sys.argv) > 1:
        RULES = {k: v for k, v in RULES.items() if k.split()[0] in sys.argv[1:]}
    res = table(RULES)
    f = lambda v, p="{:.0f}": "-" if v is None else p.format(v)
    for name in RULES:
        print("\n" + name)
        for kind in KINDS:
            r = res[name, kind]
            extra = f"  off after {f(r['off'])}, wrong shown after the change {r['wrong_after']:.1f}" if kind == "change" else ""
            print(f"  {kind:13s} on after {f(r['median']):>3s} / p90 {f(r['p90']):>3s}  never {r['never']:4.0%}  "
                  f"shown {r['share']:4.0%}  precision {f(r['precision'], '{:.0%}'):>4s}{extra}")
