"""What an experiment's scans are, read from the files themselves, and what looks unusual in them.

Everything here is a fixed rule on the metadata that the microscope wrote into each .nd2 file (no
pixels are read). "Usual" always means what most of the same experiment's folders or files have.
A finding is only reported: the user marks it as fine, or leaves the scan out.
"""
import errno
import json
import os
import queue
import re
import threading
from collections import Counter, defaultdict
from datetime import datetime
from statistics import median

import nd2
import numpy as np

from . import core

_me = threading.local()      # what applies to the thread that asks, see only_while() and downloads()
_cache = {}      # (path, size, modification time) -> metadata
_new = []        # what was read since the facts were kept the last time
_tubes = {}      # (places, times) of a folder -> looks_like_tube()
COLOR = {"FITC": "green", "TRITC": "red", "TD": "brightfield"}
WAVELENGTH = {"488": "green", "561": "red"}
MOST = 0.8       # a setting shared by this share of the files is the experiment's; the rest stand out
USUAL = 0.6      # the same for counts per folder
FAR = 1.5        # laser power or gain this many times above or below the experiment's median is out of range


AWAY = (errno.EIO, errno.ENXIO, errno.ENODEV, errno.ENOENT, errno.ESTALE, errno.ETIMEDOUT)     # what a drive that was pulled out says


# ---------- one file

def read(path):
    """Metadata of one .nd2 file. kind: image (one plane), stack (slices), large (stitched),
    other (time series, several positions, color camera), unreadable, or away (offloaded, and not downloaded for this). A file that isn't there any more, or
    whose drive is gone, raises OSError: it isn't a broken scan, and is read again when it is back."""
    st = os.stat(path)
    key = (path, st.st_size, st.st_mtime_ns)
    if key not in _cache:
        if not may_download() and is_offloaded(path):
            return dict(kind="away")        # not kept: what it is isn't known until it is downloaded
        try:
            _cache[key] = _read(path)
            _new.append(key)
        except Exception as e:
            if isinstance(e, OSError) and e.errno in AWAY or not os.path.exists(path):
                raise FileNotFoundError(errno.ENOENT, "The scan isn't there any more", path) from e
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


# ---------- what was read before, kept on this computer

FACTS = 1           # goes up when _read() gives something else
KEPT = 20000        # scans, about 0.6 KB each


def keep_facts(path):
    """Write down what is known of the scans, so the next start needs to read only new and changed ones."""
    if not _new:
        return
    _new.clear()
    rows = [[*k, {**v, "when": v["when"].isoformat() if v.get("when") else None}] for k, v in list(_cache.items())
            if v["kind"] != "unreadable"][-KEPT:]
    try:
        with open(path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump({"version": FACTS, "scans": rows}, fh, separators=(",", ":"), default=float)
        os.replace(path + ".tmp", path)
    except OSError:
        pass            # only a convenience


def load_facts(path):
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        if d["version"] != FACTS:
            return
        for p, size, changed, v in d["scans"]:
            v["when"] = datetime.fromisoformat(v["when"]) if v["when"] else None
            _cache.setdefault((p, size, changed), v)
    except (OSError, ValueError, KeyError, TypeError):
        pass


# ---------- offloaded scans: OneDrive, iCloud and the like show a file whose contents are only in the cloud.
# Reading it downloads it, which can take long and fill the disk, so the app only does that when asked to.

DATALESS = 0x40000000       # SF_DATALESS in macOS's sys/stat.h
# Windows (OneDrive "online-only" and other cloud files): FILE_ATTRIBUTE_OFFLINE, _RECALL_ON_OPEN, _RECALL_ON_DATA_ACCESS
NOT_HERE = 0x1000 | 0x40000 | 0x400000


class Offloaded(OSError):
    """This needs a scan that is offloaded, and nobody asked to download it."""


def is_offloaded(path):
    """Is only the name of this file or folder on the computer? Looking doesn't download it."""
    try:
        st = os.stat(path)
        return bool(getattr(st, "st_flags", 0) & DATALESS or getattr(st, "st_file_attributes", 0) & NOT_HERE)
    except OSError:
        return False


def downloads(yes):
    """May this thread download what is offloaded? Yes, unless it answers a page."""
    _me.may = yes


def may_download():
    return getattr(_me, "may", True)


def must_be_here(path):
    if not may_download() and is_offloaded(path):
        raise Offloaded(errno.EAGAIN, "This scan is offloaded", path)


def offloaded(folders):
    """{"n", "bytes", "unknown": how many of them were never read} of the offloaded scans in these folders."""
    out = dict(n=0, bytes=0, unknown=0)
    for p in offloaded_files(folders):
        st = os.stat(p)
        out["n"] += 1
        out["bytes"] += st.st_size
        out["unknown"] += (p, st.st_size, st.st_mtime_ns) not in _cache
    return out


def offloaded_files(folders):
    if not hasattr(os.stat_result, "st_flags") and not hasattr(os.stat_result, "st_file_attributes"):
        return []
    return [p for d in folders if not d.startswith("/Volumes/") for p in core.matching(d, core.ND2) if is_offloaded(p)]


def fetch(path):
    """Download a file: reading from it does that. OSError if it can't be."""
    if is_offloaded(path):
        with open(path, "rb") as fh:
            fh.read(1)
            if is_offloaded(path):      # only a part came
                while fh.read(1 << 20):
                    pass
    return True


# ---------- reading many files, while somebody waits

class Stopped(Exception):
    """Other folders were chosen while these were being read."""


far = {"doing": "", "done": 0, "total": 0}      # what is done while an experiment is opened, and how far it is


def doing(what="", done=0, total=0):
    far.update(doing=what, done=done, total=total)


def only_while(wanted):
    """What this thread reads is only wanted while wanted() is true: check() ends it after that."""
    _me.wanted = wanted


def check():
    if not getattr(_me, "wanted", lambda: True)():
        raise Stopped()


def side_by_side(one, items, what, n=8):
    """[one(x) for x in items], n at a time, so a slow drive isn't waited for one file at a time. None where the
    file was gone. A drive that stops answering keeps neither check() nor closing the app waiting."""
    items, out, todo, got = list(items), [], queue.SimpleQueue(), queue.SimpleQueue()
    for x in enumerate(items):
        todo.put(x)
    stop, may = threading.Event(), may_download()

    def work():
        downloads(may)
        while not stop.is_set():
            try:
                i, x = todo.get_nowait()
            except queue.Empty:
                return
            try:
                got.put((i, one(x), None))
            except OSError:
                got.put((i, None, None))
            except Exception as e:
                got.put((i, None, e))
    for _ in range(min(n, len(items))):
        threading.Thread(target=work, daemon=True).start()
    try:
        doing(what, 0, len(items))
        while len(out) < len(items):
            check()
            try:
                out.append(got.get(timeout=0.3))
            except queue.Empty:
                continue
            if out[-1][2]:
                raise out[-1][2]
            doing(what, len(out), len(items))
    finally:
        stop.set()
    return [v for _, v, _ in sorted(out, key=lambda x: x[0])]


def read_ahead(folders):
    """Read the files of many folders that weren't read yet."""
    known = {k[0] for k in list(_cache)}
    ps = [p for d in folders for p in core.matching(d, core.ND2) if p not in known]
    if ps:
        side_by_side(read, ps, "read")


def files(folder):
    """{file name without .nd2: metadata}, in natural order."""
    ps = sorted(core.matching(folder, core.ND2), key=core.natural_key)
    return {os.path.splitext(os.path.basename(p))[0]: read(p) for p in ps}


def is_capture(path):
    """One plane, whatever its name. A file that can't be read counts if it is named like one, so the
    problem shows up instead of the scan silently missing."""
    k = read(path)["kind"]
    return k == "image" or (k == "unreadable" and "captur" in os.path.basename(path).lower())


# ---------- folder names

ROLES = ("condition", "both", "day", "replicate", "position", "ignore")      # both: WT3 is condition WT, sample 3
FIELDS = ("condition", "sample", "day", "position")
GUESS = {"d": "day", "day": "day", "r": "replicate", "rep": "replicate", "p": "position", "pos": "position"}
TUBE = re.compile(r"[A-Za-z]\d+_P\d+|[A-Za-z]+")      # A3_P1: condition A, sample 3, position P1 (or only a word)


def _tokens(name):
    """'FI_D03_r1' -> [('*', 'FI', 'FI'), ('D', '3', 'D3'), ('r', '1', 'r1')]: (key, value, text).
    Numbers on their own are '#' (the next one '#2'), words '*' (the next one '*2'), because the same letters
    can mean something else further on; a date written as one number is 'date'."""
    out, n, w = [], 0, 0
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
            w += 1
            out.append(("*" if w == 1 else f"*{w}", t, t))
    return out


LETTER = re.compile(r"\d?[A-Za-z]")      # 'a', or '0b': numbers the positions when it ends the name


def _guess(toks, tube=False):
    """What each part means, from all names together. Letters with a number at the start are a condition
    and its sample (WT1, WT2), unless something after them numbers the samples: r1, or a number alone.
    What is the same in every name (the experiment's number) tells no samples apart, so it isn't one."""
    keys = list(dict.fromkeys(k for t in toks.values() for k, _, _ in t))
    role = {k: GUESS.get(k.lower()) for k in keys}
    have = {k: [v for t in toks.values() for x, v, _ in t if x == k] for k in keys}
    same = set() if len(toks) < 2 else {k for k in keys if len(have[k]) == len(toks) and len(set(have[k])) == 1}
    role.update({k: "ignore" for k in same if k.startswith("#")})
    numbers = [k for k in keys if k.startswith("#") and k not in same]
    if "replicate" not in role.values() and numbers:
        role[numbers[0]] = "replicate"
        if len(numbers) > 1 and "position" not in role.values():
            role[numbers[1]] = "position"
    for k in keys:
        mine = [[x for x, _, _ in t] for t in toks.values() if k in [x for x, _, _ in t]]
        if k in same or role[k] and len(mine) == len(toks) and not tube:      # P1, P2, P3: places, not samples of "P"
            continue
        if k[0] not in "*#" and k != "date" and all(t[0] == k and not any(role[x] == "replicate" for x in t[1:]) for t in mine):
            role[k] = "both"
    # JZ9_014_2_a, _b: letters after the sample are places on it
    last = [t[-1][0] for t in toks.values() if t]
    for k in keys:
        if k[0] == "*" and k not in same and "position" not in role.values() and all(LETTER.fullmatch(v) for v in have[k]) and \
                last.count(k) == len(have[k]) and all(any(role[x] == "replicate" for x, _, _ in t) for t in toks.values() if t[-1][0] == k):
            role[k] = "position"
    out = {k: r or ("ignore" if k == "date" else "condition") for k, r in role.items()}
    if any(r in ("condition", "both") for k, r in out.items() if k not in same):     # JZ9 in front of every condition says nothing
        out.update({k: "ignore" for k in same if out[k] == "condition" and k[0] != "*"})
    return out


def read_names(names, roles=None, labels=None):
    """({folder: {condition, sample, day, position}}, parts). The names are read together.
    roles {part: role} are the user's corrections, and labels {folder: {"sample": "3", …}} what was typed in
    for single folders, whatever their names say. parts: [{key, values, role}] for the setup page,
    empty for the A3_P1 form, which needs no choice."""
    toks = {n: _tokens(n) for n in names}
    tube = all(TUBE.fullmatch(n) for n in names) and any("_" in n for n in names)
    role = _guess(toks, tube)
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
        out[n].update({k: v for k, v in ((labels or {}).get(n) or {}).items() if k in FIELDS})
    # a number that is the same in every name leaves nothing to choose
    return out, [] if tube else [dict(key=k, values=sorted(v, key=core.natural_key), role=role[k]) for k, v in values.items()
                                 if not (k[0] == "#" and len(v) == 1 and role[k] == "ignore")]


# ---------- layout

def widths(ims):
    """{image: how wide it is on the sample, um}, to tell which images show the same place."""
    return {n: m["um"] * m["width"] for n, m in ims.items() if m.get("um") and m.get("width")}


def places(ims):
    """({image: (x, y)}, {image: time}, {image: width}): what the layout is worked out from."""
    return {n: (m["x"], m["y"]) for n, m in ims.items()}, {n: m["when"] for n, m in ims.items()}, widths(ims)


def _pairs(folders):
    """[(name, path)] of {name: path}, or of a list of paths."""
    return list(folders.items()) if isinstance(folders, dict) else [(os.path.basename(p.rstrip("/")), p) for p in folders]


def looks_like_tube(positions, times=None, sizes=None):
    """At least one cut with 3 or 4 scans, each on its own side: true for a cut with a missing scan,
    not for spots in a row."""
    if len(positions) < 3:
        return False
    ori, _ = core.orientations(positions, times, sizes)
    cuts = defaultdict(list)
    for o in ori.values():
        if o["use"]:
            cuts[o["cut"]].append(o)
    return any(len(c) in (3, 4) and len({o["rot"] for o in c}) == len(c) and
               all(abs((o["exact"] - o["rot"] + 180) % 360 - 180) <= core.MAX_ANGLE_OFF for o in c) for c in cuts.values())


def detect_layout(folders, ignore=None):
    """'tube' (4 scans around each cut, turned) or 'spots' (separate places, not turned), by majority."""
    votes = []
    for name, d in _pairs(folders):
        out = set((ignore or {}).get(name, []))
        ims = {n: m for n, m in files(d).items() if m["kind"] == "image" and n not in out}
        if ims:
            votes.append(_is_tube(ims))
    return "tube" if not votes or sum(votes) * 2 >= len(votes) else "spots"


def _is_tube(ims):
    key = tuple((n, m["x"], m["y"], m["when"], m["um"], m["width"]) for n, m in ims.items())
    if key not in _tubes:
        _tubes[key] = looks_like_tube(*places(ims))
    return _tubes[key]


def has_red(folders, ignore=None):
    """Do the captures in these folders have a red channel? Without one there is no live and dead. Most
    of them decide, so one misplaced file doesn't change what the whole experiment is."""
    red = ["TRITC" in m["channels"] for name, d in _pairs(folders) for n, m in files(d).items()
           if m["kind"] == "image" and n not in (ignore or {}).get(name, [])]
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
        ori, _ = core.orientations(*places(ims))
        return sum(o["use"] or o["alone"] for o in ori.values())
    names = list(ims)
    return len(core._retake_groups(names, np.array([(ims[n]["x"], ims[n]["y"]) for n in names], dtype=float), core._near(widths(ims))))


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


def check_folder(ims, stacks, usual, tube, left=None):
    """Findings for one folder, from its images and z-stacks and what is usual in the experiment.
    fact: what was found, without the wording, so a finding marked as fine stays so until that
    changes."""
    out = []
    add = lambda rule, text, file=None, fact="": out.append(dict(rule=rule, file=file, text=text, fact=fact))
    odd, missing = _numbering(ims, usual["stem"], usual["starts_at_0"]) if usual["stem"] is not None else ([], [])
    out += odd
    n = _spots(ims, tube)
    if usual["spots"] and n != usual["spots"] and (not left or _spots({**ims, **left}, tube) != usual["spots"]):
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

    ori = core.orientations(*places(ims))[0] if tube and ims else {}
    again = _again(ims, ori)
    for old, new in again:
        add("again", f"{_join(new)} {'was' if len(new) == 1 else 'were'} taken one after the other at the places of {_join(old)}, so the older "
                     "ones aren't used. If they are a second cut, choose “Use it as well” on step 2.", fact=[old, new])
    for a, m in stacks.items():
        if usual["slices"] and abs(m["slices"] - usual["slices"]) > 0.05 * usual["slices"]:
            add("slices", f"{a} has {m['slices']} slices, most have {usual['slices']}.", a)
        near = min((((m["x"] - i["x"]) ** 2 + (m["y"] - i["y"]) ** 2) ** 0.5 for i in ims.values()), default=0)
        if tube and near > core.SAME_SPOT and not any(core.side_of(m["x"], m["y"], places(ims)[0], ori)[1:]):
            add("stack-place", f"{a} is {near / 1000:.1f} mm from the nearest image, so it isn't turned.", a)
    return out


def _again(ims, ori):
    """[(older, newer)]: two or more retakes of one cut, taken in one go. Usually retakes, but it can also be
    another cut, laid where the first one was."""
    if not ori or not all(m["when"] for m in ims.values()):
        return []
    order = sorted(ims, key=lambda n: ims[n]["when"])
    out = []
    for cut in sorted({o["cut"] for o in ori.values()}):
        old = [n for n, o in ori.items() if o["retake_of"] and o["cut"] == cut]
        new = sorted({ori[n]["retake_of"] for n in old}, key=order.index)
        if len(new) > 1 and order.index(new[-1]) - order.index(new[0]) == len(new) - 1:
            out.append((sorted(old, key=core.natural_key), new))
    return out


SETTINGS = {
    "objective": lambda v: f"objective {v}", "um": lambda v: f"{v:g} µm per pixel", "zoom": lambda v: f"scanner zoom {v}",
    "average": lambda v: f"line averaging {v}", "channels": lambda v: "channels " + _join(COLOR.get(c, c) for c in v),
    "width": lambda v: f"{v} pixels wide",
}


def describe(folders, roles=None, layout="auto", ignore=None, labels=None):
    """The whole experiment. folders {name: path}; ignore {folder: [files left out]}.
    Returns {counts, layout, names, shared, varies, findings: {folder: [...]}}."""
    ignore = ignore or {}
    every = {n: files(p) for n, p in folders.items()}
    used = {n: {f: m for f, m in fs.items() if f not in ignore.get(n, [])} for n, fs in every.items()}
    of = lambda n, kind: {f: m for f, m in used[n].items() if m["kind"] == kind}
    ims = {n: of(n, "image") for n in folders}
    stacks = {n: of(n, "stack") for n in folders}
    all_im = [m for v in ims.values() for m in v.values()]
    detected = detect_layout(folders, ignore)
    lay = detected if layout == "auto" else layout
    read, parts = read_names(list(folders), roles, labels)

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
        findings[n] += check_folder({f: m for f, m in ims[n].items() if f not in stray.get(n, ())}, stacks[n], usual, lay == "tube",
                                    {f: m for f, m in every[n].items() if m["kind"] == "image" and f not in used[n]})
    if layout == "auto" and many:       # one choice holds for all folders, so say which ones it may not fit
        for n in folders:
            if len(ims[n]) > 2 and _is_tube(ims[n]) != (lay == "tube"):
                findings[n].append(dict(rule="shape", file=None, text="The images don't sit on the sides of a cut, but are turned as if they did." if lay == "tube"
                                        else "The images sit on the sides of a cut, but aren't turned. Choose the layout on step 1 if this is a tube."))
    first = next((n for n in folders if ims[n]), None)
    for key, say in SETTINGS.items():       # nothing is usual: the values are only listed
        if first and usual[key] is None and key in ("objective", "um", "width"):
            c = Counter(m[key] for m in all_im if m[key] is not None).most_common()
            if len(c) > 1:
                findings[first].append(dict(rule=f"mixed-{key}", file=None, fact=[v for v, _ in c], text="The experiment mixes images with " +
                                            _join(f"{say(v)} ({k})" for v, k in c) + "."))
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
        layout=lay, detected=detected, names=read, named=read_names(list(folders), roles)[0], parts=parts,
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
    lay = {n: core.orientations(*places(ims[n]))[0] for n in ims if ims[n]}
    cuts = {n: [[f for f, o in ori.items() if o["cut"] == c and (o["use"] or o["alone"])] for c in sorted({o["cut"] for o in ori.values()})] for n, ori in lay.items()}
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
