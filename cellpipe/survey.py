"""What an experiment's scans are, read from the files themselves, and what looks unusual in them.

Everything here is a fixed rule on the metadata that the microscope wrote into each .nd2 file (no
pixels are read). "Usual" always means what most of the same experiment's folders or files have.
A finding is only reported: the user marks it as fine, or leaves the scan out.
"""
import json
import os
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from statistics import median

import nd2
import numpy as np

from . import core

_cache = {}      # (path, size, modification time) -> metadata
_tubes = {}      # (places, times) of a folder -> looks_like_tube()
COLOR = {"FITC": "green", "TRITC": "red", "TD": "brightfield"}
WAVELENGTH = {"488": "green", "561": "red"}
MOST = 0.8       # a setting shared by this share of the files is the experiment's; the rest stand out
USUAL = 0.6      # the same for counts per folder
SAME_SPOT = 600  # um: a z-stack this close to an image shows the same side of the cut, so it is turned like it
FAR = 1.5        # laser power or gain this many times above or below the experiment's median is out of range


# ---------- one file

def read(path):
    """Metadata of one .nd2 file. kind: image (one plane), stack (slices), large (stitched),
    other (time series, several positions, color camera) or unreadable."""
    st = os.stat(path)
    key = (path, st.st_size, st.st_mtime_ns)
    if key not in _cache:
        try:
            _cache[key] = _read(path)
        except Exception as e:
            _cache[key] = dict(kind="unreadable", error=f"{type(e).__name__}: {e}")
    return _cache[key]


def _read(path):
    with nd2.ND2File(path) as f:
        z = dict(f.sizes)
        ch = f.metadata.channels
        p = f.frame_metadata(0).channels[0].position.stagePositionUm
        v = f.voxel_size()
        text = f.text_info or {}
        when, rgb = core._when(f), f.is_rgb
    side = max(z["X"], z["Y"])
    if rgb or any(n > 1 for k, n in z.items() if k not in "ZCYX"):
        kind = "other"
    elif z.get("Z", 1) > 1:
        kind = "stack"
    elif side > 2048 and side & (side - 1):   # a scan is 1024 or 2048 wide; a stitched image is any size
        kind = "large"
    else:
        kind = "image"
    cap = text.get("capturing", "")
    laser, gain = {}, {}
    for w, power, hv in re.findall(r"\{Laser Wavelength\}: ([\d.]+)\s*\{Laser Power\}: ([\d.]+)\s*\{PMT HV\}: (\d+)", cap):
        c = WAVELENGTH.get(w.split(".")[0], f"{float(w):g} nm")
        laser[c], gain[c] = float(power), int(hv)
    one = lambda rx: (m := re.search(rx, cap)) and m[1]
    m = ch[0].microscope
    cam = re.search(r"Camera Name: ([^\r\n]+)", text.get("description", ""))
    return dict(kind=kind, channels=[c.channel.name for c in ch], x=p.x, y=p.y, when=when, width=z["X"], height=z["Y"],
                slices=z.get("Z", 1), step_um=round(v.z, 2), um=round(v.x, 3), objective=m.objectiveName,
                na=m.objectiveNumericalAperture, immersion=m.immersionRefractiveIndex, pinhole_um=round(m.pinholeDiameterUm or 0, 1) or None,
                camera=cam and cam[1].strip(), laser=laser, gain=gain, zoom=one(r"\{Scanner Zoom\}: ([\d.]+)"),
                average=one(r"Average/Integrate Count\}: (\d+)"), gain_linear=one(r"\{HV LinearCorrection\}: (\w+)"))


def read_ahead(folders):
    """Read the files of many folders side by side, so a slow drive isn't waited for one file at a time."""
    ps = [p for d in folders for p in core.matching(d, "*.nd2")]
    known = {k[0] for k in _cache}
    ps = [p for p in ps if p not in known]
    if len(ps) > 8:
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(read, ps))


def files(folder):
    """{file name without .nd2: metadata}, in natural order."""
    ps = sorted(core.matching(folder, "*.nd2"), key=core.natural_key)
    return {os.path.splitext(os.path.basename(p))[0]: read(p) for p in ps}


def is_capture(path):
    """One plane, whatever its name. A file that can't be read counts if it is named like one, so the
    problem shows up instead of the scan silently missing."""
    k = read(path)["kind"]
    return k == "image" or (k == "unreadable" and "captur" in os.path.basename(path).lower())


# ---------- folder names

ROLES = ("condition", "both", "day", "replicate", "position", "ignore")      # both: WT3 is condition WT, sample 3
GUESS = {"d": "day", "day": "day", "r": "replicate", "rep": "replicate", "p": "position", "pos": "position"}
TUBE = re.compile(r"[A-Za-z]\d+_P\d+|[A-Za-z]+")      # A3_P1: condition A, sample 3, position P1 (or only a word)


def _tokens(name):
    """'FI_D03_r1' -> [('*', 'FI', 'FI'), ('D', '3', 'D3'), ('r', '1', 'r1')]: (key, value, text).
    Numbers on their own are '#' (the next one '#2'), a date written as one number is 'date'."""
    out, n = [], 0
    for t in re.split(r"[_\-\s]+", name):
        m = re.fullmatch(r"([A-Za-z]*)(\d+)", t)
        if m and m[1]:
            out.append((m[1], str(int(m[2])), m[1] + str(int(m[2]))))     # D03 is day 3, like D3
        elif m and len(t) in (6, 8):
            out.append(("date", t, t))
        elif m:
            n += 1
            out.append(("#" if n == 1 else f"#{n}", str(int(t)), str(int(t))))
        elif t:
            out.append(("*", t, t))
    return out


def _guess(toks):
    """What each part means, from all names together. Letters with a number at the start are a condition
    and its sample (WT1, WT2), unless something after them numbers the samples: r1, or a number alone."""
    keys = list(dict.fromkeys(k for t in toks.values() for k, _, _ in t))
    role = {k: GUESS.get(k.lower()) for k in keys}
    numbers = [k for k in keys if k.startswith("#")]
    if "replicate" not in role.values() and numbers:
        role[numbers[0]] = "replicate"
        if len(numbers) > 1 and "position" not in role.values():
            role[numbers[1]] = "position"
    for k in keys:
        mine = [[x for x, _, _ in t] for t in toks.values() if k in [x for x, _, _ in t]]
        if k[0] not in "*#" and k != "date" and all(t[0] == k and not any(role[x] == "replicate" for x in t[1:]) for t in mine):
            role[k] = "both"
    return {k: r or ("ignore" if k == "date" else "condition") for k, r in role.items()}


def read_names(names, roles=None):
    """({folder: {condition, sample, day, position}}, parts). The names are read together.
    roles {part: role} are the user's corrections. parts: [{key, values, role}] for the setup page,
    empty for the A3_P1 form, which needs no choice."""
    toks = {n: _tokens(n) for n in names}
    tube = all(TUBE.fullmatch(n) for n in names) and any("_" in n for n in names)
    role = _guess(toks)
    if not tube:
        role.update({k: r for k, r in (roles or {}).items() if k in role and r in ROLES})
    out, values = {}, defaultdict(set)
    for n, t in toks.items():
        got = defaultdict(list)
        for k, v, text in t:
            values[k].add(text)
            r = role[k]
            if r == "both":
                got["condition"].append(k if k.isalpha() else text)
                got["replicate"].append(v)
            else:
                got[r].append(text if r in ("condition", "position") else v)
        out[n] = dict(condition=" ".join(got["condition"]), sample=" ".join(got["replicate"]),
                      day=" ".join(got["day"]), position=" ".join(got["position"]))
    return out, [] if tube else [dict(key=k, values=sorted(v, key=core.natural_key), role=role[k]) for k, v in values.items()]


# ---------- layout

def looks_like_tube(positions, times=None):
    """At least one cut with 3 or 4 scans, each on its own side: true for a cut with a missing scan,
    not for spots in a row."""
    if len(positions) < 3:
        return False
    ori, _ = core.orientations(positions, times)
    cuts = defaultdict(list)
    for o in ori.values():
        if o["use"]:
            cuts[o["cut"]].append(o)
    return any(len(c) in (3, 4) and len({o["rot"] for o in c}) == len(c) and
               all(abs((o["exact"] - o["rot"] + 180) % 360 - 180) <= core.MAX_ANGLE_OFF for o in c) for c in cuts.values())


def detect_layout(folders, ignore=None):
    """'tube' (4 scans around each cut, turned) or 'spots' (separate places, not turned), by majority."""
    votes = []
    for d in folders:
        out = set((ignore or {}).get(os.path.basename(d.rstrip("/")), []))
        ims = {n: m for n, m in files(d).items() if m["kind"] == "image" and n not in out}
        if ims:
            key = tuple((n, m["x"], m["y"], m["when"]) for n, m in ims.items())
            if key not in _tubes:
                _tubes[key] = looks_like_tube({n: (m["x"], m["y"]) for n, m in ims.items()}, {n: m["when"] for n, m in ims.items()})
            votes.append(_tubes[key])
    return "tube" if not votes or sum(votes) * 2 >= len(votes) else "spots"


def has_red(folders, ignore=None):
    """Do the captures in these folders have a red channel? Without one there is no live and dead. Most
    of them decide, so one misplaced file doesn't change what the whole experiment is."""
    red = ["TRITC" in m["channels"] for d in folders for n, m in files(d).items()
           if m["kind"] == "image" and n not in (ignore or {}).get(os.path.basename(d.rstrip("/")), [])]
    return bool(red) and 2 * sum(red) >= len(red)


# ---------- checks

def _common(values, share):
    """The value that at least this share has, or None."""
    c = Counter(values)
    if not c:
        return None
    v, n = c.most_common(1)[0]
    return v if n >= share * sum(c.values()) else None


def _join(items):
    items = [str(i) for i in items]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _ago(s):
    return f"{s:.0f} s" if s < 120 else f"{s / 60:.0f} min" if s < 7200 else f"{s / 3600:.0f} h"


def _stem(name):
    m = re.fullmatch(r"(.*?) ?(\d+)?", name)
    return m[1], int(m[2] or 0)


def _spots(ims, tube=False):
    """Number of different places: images closer than a retake's distance are one, unless they are of two cuts."""
    if not ims:
        return 0
    if tube:
        ori, _ = core.orientations({n: (m["x"], m["y"]) for n, m in ims.items()}, {n: m["when"] for n, m in ims.items()})
        return sum(o["use"] for o in ori.values())
    names = list(ims)
    return len(core._retake_groups(names, np.array([(ims[n]["x"], ims[n]["y"]) for n in names], dtype=float)))


def _numbering(ims, stem, starts_at_0):
    """Odd names, and numbers missing from 'Captured, Captured 1, Captured 2…'."""
    out = []
    have = {_stem(n)[1]: n for n in ims if _stem(n)[0] == stem}
    if not have:
        return out, []
    gaps = [i for i in range(0 if starts_at_0 else 1, max(have) + 1) if i not in have]
    label = lambda i: f"{stem} {i}" if i else stem
    timed = sorted((n for n in ims if ims[n]["when"]), key=lambda n: ims[n]["when"])
    for n in [n for n in ims if _stem(n)[0] != stem]:
        text, after = f"“{n}” isn't named like the other images ({stem}, {stem} 1, …).", None
        if n in timed:
            later = [m for m in timed[timed.index(n) + 1:] if _stem(m)[0] == stem]
            after = later[0] if later else None
        slot = _stem(after)[1] - 1 if after else None
        if slot in gaps:
            gaps.remove(slot)
            s = (ims[after]["when"] - ims[n]["when"]).total_seconds()
            text += f" It was taken {_ago(s)} before {after}, so it is probably {label(slot)}."
        out.append(dict(rule="name", file=n, text=text))
    return out, [label(i) for i in gaps]


def check_folder(ims, stacks, usual, tube):
    """Findings for one folder, from its images and z-stacks and what is usual in the experiment.
    fact: what was found, without the wording, so a finding marked as fine stays so until that
    changes."""
    out = []
    add = lambda rule, text, file=None, fact="": out.append(dict(rule=rule, file=file, text=text, fact=fact))
    odd, missing = _numbering(ims, usual["stem"], usual["starts_at_0"]) if usual["stem"] is not None else ([], [])
    out += odd
    n = _spots(ims, tube)
    if usual["spots"] and n != usual["spots"]:
        what = f" {_join(missing)} {'is' if len(missing) == 1 else 'are'} missing." if missing and n < usual["spots"] else ""
        add("count", f"{n} places scanned, most folders have {usual['spots']}.{what}", fact=n)
    if usual["stacks"] and len(stacks) < usual["stacks"]:
        add("stacks", f"{len(stacks) or 'No'} z-stack{'' if len(stacks) == 1 else 's'}, most folders have {usual['stacks']}.", fact=len(stacks))

    timed = {a: m for a, m in ims.items() if m["when"]}
    seen = {}
    for a, m in timed.items():      # the same second at the same place: one scan saved or copied twice
        k = (m["when"], round(m["x"]), round(m["y"]))
        if k in seen:
            add("copy", f"{a} and {seen[k]} are the same scan (same time and place).", a)
        seen.setdefault(k, a)
    order = [a for a in sorted(timed, key=lambda a: timed[a]["when"]) if _stem(a)[0] == usual["stem"]]
    late = [a for i, a in enumerate(order) if any(_stem(b)[1] > _stem(a)[1] for b in order[:i])]
    if late:
        add("order", f"{_join(late)} {'was' if len(late) == 1 else 'were'} taken after higher-numbered images, so "
                     f"{'it' if len(late) == 1 else 'they'} may have been retaken or renamed.", fact=late)
    days = sorted({m["when"].date() for m in timed.values()})
    if len(days) > 1:
        add("days", f"Scanned on {len(days)} different days ({_join(d.isoformat() for d in days)}).", fact=len(days))

    differ = []         # (images, rule, text on its own, text among others, fact)
    for key, say in SETTINGS.items():   # what nearly every image shares; the exceptions by value
        by = defaultdict(list)
        for a, m in ims.items():
            if usual[key] is not None and m[key] != usual[key]:
                by[str(m[key])].append(a)
        for a in by.values():
            has, rest = say(ims[a[0]][key]), say(usual[key])
            differ.append((a, key, f"{_join(a)}: {has}; the rest of the experiment has {rest}.", f"{has} (not {' '.join(w for w in rest.split() if key == 'channels' or w not in has.split()) or rest})", [a, ims[a[0]][key]]))
    for what, name in (("laser", "laser power"), ("gain", "detector gain")):
        for c, mid in usual[what].items():      # moderate differences are expected: only what is far off
            by = defaultdict(list)
            for a, m in ims.items():
                if (v := m[what].get(c)) is not None and mid and not mid / FAR <= v <= mid * FAR:
                    by[v].append(a)
            for v, a in by.items():
                differ.append((a, f"{what}-{c}", f"{c.capitalize()} {name} {v:g} for {_join(a)}, far from the rest of the experiment (typically {mid:g}).",
                               f"{c} {name} {v:g} (typically {mid:g})", [a, v]))
    by = defaultdict(list)      # an image taken with other settings usually differs in several: that is one thing to look at
    for d in differ:
        by[tuple(d[0])].append(d)
    for a, ds in by.items():
        one = a[0] if len(a) == 1 else None
        if len(ds) > 1:
            add("settings", f"{_join(a)}: {', '.join(d[3] for d in ds)}.", one, fact=[list(a), [[d[1], d[4][1]] for d in ds]])
        else:
            add(ds[0][1], ds[0][2], None if "-" in ds[0][1] else one, fact=ds[0][4])

    for a, m in stacks.items():
        if usual["slices"] and abs(m["slices"] - usual["slices"]) > 0.05 * usual["slices"]:
            add("slices", f"{a} has {m['slices']} slices, most have {usual['slices']}.", a)
        near = min((((m["x"] - i["x"]) ** 2 + (m["y"] - i["y"]) ** 2) ** 0.5 for i in ims.values()), default=0)
        if tube and near > SAME_SPOT:
            add("stack-place", f"{a} is {near / 1000:.1f} mm from the nearest image, so it isn't turned.", a)
    return out


SETTINGS = {
    "objective": lambda v: f"objective {v}", "um": lambda v: f"{v:g} µm per pixel", "zoom": lambda v: f"scanner zoom {v}",
    "average": lambda v: f"line averaging {v}", "channels": lambda v: "channels " + _join(COLOR.get(c, c) for c in v),
    "width": lambda v: f"{v} pixels wide",
}


def describe(folders, roles=None, layout="auto", ignore=None):
    """The whole experiment. folders {name: path}; ignore {folder: [files left out]}.
    Returns {counts, layout, names, shared, varies, findings: {folder: [...]}}."""
    ignore = ignore or {}
    every = {n: files(p) for n, p in folders.items()}
    used = {n: {f: m for f, m in fs.items() if f not in ignore.get(n, [])} for n, fs in every.items()}
    of = lambda n, kind: {f: m for f, m in used[n].items() if m["kind"] == kind}
    ims = {n: of(n, "image") for n in folders}
    stacks = {n: of(n, "stack") for n in folders}
    all_im = [m for v in ims.values() for m in v.values()]
    detected = detect_layout(folders.values(), ignore)
    lay = detected if layout == "auto" else layout
    read, parts = read_names(list(folders), roles)

    stem = _common([_stem(f)[0] for v in ims.values() for f in v], USUAL)
    many = len(folders) >= 3
    per = lambda vals: _common(vals, USUAL) if many else None
    usual = {k: _common([tuple(m[k]) if k == "channels" else m[k] for m in all_im], MOST) for k in SETTINGS}
    if usual["channels"]:
        usual["channels"] = list(usual["channels"])
    usual.update(stem=stem, spots=per([_spots(v, lay == "tube") for v in ims.values()]), stacks=per([len(v) for v in stacks.values()]),
                 slices=_common([m["slices"] for v in stacks.values() for m in v.values()], USUAL),
                 starts_at_0=bool(per([any(_stem(f) == (stem, 0) for f in v) for v in ims.values()])))
    colors = sorted({c for m in all_im for c in m["gain"]})
    for what in ("laser", "gain"):
        usual[what] = {c: median(m[what][c] for m in all_im if c in m[what]) for c in colors}

    findings = {n: [] for n in folders}
    stray = _check_places(ims, findings) if lay == "tube" else {}
    for n in folders:
        for f, m in used[n].items():
            if m["kind"] == "unreadable":
                findings[n].append(dict(rule="unreadable", file=f, text=f"{f} can't be read. It may be damaged or only partly copied."))
            elif m["kind"] == "other":
                findings[n].append(dict(rule="other", file=f, text=f"{f} is a time series, has several positions or is a color image. The app doesn't use it."))
        findings[n] += check_folder({f: m for f, m in ims[n].items() if f not in stray.get(n, ())}, stacks[n], usual, lay == "tube")
    _check_sets(read, findings)
    _check_alike(read, findings)
    for n, fs in findings.items():
        for f in fs:
            f["id"] = f"{f['rule']}|{f['file'] or ''}|{json.dumps(f.pop('fact', ''), default=str)}"

    span = sorted(m["when"] for m in all_im if m["when"])
    values = lambda k: [[v, n] for v, n in Counter(m[k] for m in all_im if m[k] is not None).most_common()]
    return dict(
        counts=dict(folders=len(folders), images=len(all_im), stacks=sum(map(len, stacks.values())),
                    large=sum(len(of(n, "large")) for n in folders), left_out=sum(len(v) for n, v in ignore.items() if n in folders)),
        layout=lay, detected=detected, names=read, parts=parts,
        channels=[[list(v), n] for v, n in Counter(tuple(m["channels"]) for m in all_im).most_common()],
        objective=values("objective"), um=values("um"), slices=[[v, n] for v, n in Counter(
            m["slices"] for v in stacks.values() for m in v.values()).most_common()],
        laser={c: _counts(all_im, "laser", c) for c in colors}, gain={c: _counts(all_im, "gain", c) for c in colors},
        gain_by={c: _by_group(ims, read, c) for c in colors if len(_counts(all_im, "gain", c)) > 1},
        first=span[0].isoformat() if span else None, last=span[-1].isoformat() if span else None,
        days=len({w.date() for w in span}), findings=findings)


def _counts(ims, what, c):
    return [[v, n] for v, n in sorted(Counter(m[what][c] for m in ims if c in m[what]).items())]


def group_label(r):
    """What is compared in the plots: the condition, on one day if the names have days."""
    return " ".join(x for x in (r["condition"], f"day {r['day']}" if r["day"] else "") if x) or "no condition"


def _by_group(ims, read, c):
    """[[condition and day, [[gain, images], …]], …] to see whether the gain follows what is compared."""
    g = defaultdict(list)
    for n, v in ims.items():
        g[group_label(read[n])] += v.values()
    return [[k, _counts(v, "gain", c)] for k, v in sorted(g.items(), key=lambda i: core.natural_key(i[0]))]


def _check_places(ims, findings):
    """An image that has no cut in its own folder but is the missing side of one in another: in the wrong
    folder. Returns {folder: [files]}."""
    stray = defaultdict(list)
    at = {n: {f: (m["x"], m["y"]) for f, m in v.items()} for n, v in ims.items()}
    when = {n: {f: m["when"] for f, m in v.items()} for n, v in ims.items()}
    lay = {n: core.orientations(at[n], when[n])[0] for n in ims if ims[n]}
    cuts = {n: [[f for f, o in ori.items() if o["cut"] == c and o["use"]] for c in sorted({o["cut"] for o in ori.values()})] for n, ori in lay.items()}
    for n in lay:
        for f in [c[0] for c in cuts[n] if len(c) == 1 and len(cuts[n]) > 1]:
            for other in lay:
                three = next((c for c in cuts[other] if other != n and len(c) == 3 and
                              core._cross(np.array([at[n][f]] + [at[other][g] for g in c], dtype=float))), None)
                if three:
                    stray[n].append(f)
                    t, ts = when[n][f], sorted(w for w in when[other].values() if w)
                    also = " and was taken between its images" if t and ts and ts[0] < t < ts[-1] else ""
                    findings[n].append(dict(rule="folder", file=f, fact=other, text=f"{f} is probably in the wrong folder: it is the side that "
                                            f"is missing from {other} ({_join(three)}){also}. If so, move the file to {other}."))
                    break
    return stray


def _check_sets(read, findings):
    """Samples without all the positions, or groups without all the replicates, that the others have."""
    pos = any(r["position"] for r in read.values())
    key = (lambda r: (r["condition"], r["day"], r["sample"])) if pos else (lambda r: (r["condition"], r["day"]))
    member = "position" if pos else "sample"
    sets = defaultdict(dict)
    for n, r in read.items():
        sets[key(r)][r[member]] = n
    usual = _common([tuple(sorted(s)) for s in sets.values()], USUAL) if len(sets) >= 3 else None
    for s in sets.values():
        gone = [m for m in usual or () if m not in s]
        if gone:
            first = min(s.values(), key=core.natural_key)
            word = "position" if pos else "replicate"
            findings[first].append(dict(rule="set", file=None, text=f"No folder for {word} {_join(gone)} of this "
                                        f"{'sample' if pos else 'group'}; most others have one."))


def _check_alike(read, findings):
    """Conditions that differ only in capitals or punctuation: probably one condition, typed in two ways."""
    by = defaultdict(lambda: defaultdict(list))
    for n, r in read.items():
        if r["condition"]:
            by[re.sub(r"[\W_]+", "", r["condition"]).lower() or r["condition"]][r["condition"]].append(n)
    for alike in by.values():
        most = max(alike, key=lambda c: len(alike[c]))
        for c, ns in alike.items():
            if c != most:
                for n in ns:
                    findings[n].append(dict(rule="alike", file=None, fact=[c, most], text=f"Condition “{c}” looks like “{most}” but counts as "
                                            "another one. If they are the same, rename the scan folder."))
