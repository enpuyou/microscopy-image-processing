"""Microscopy Image Processing web app: a local page to choose, check and process scan folders.

Start:   uv run app.py            (or double-click Start.command on a Mac)
Then open http://127.0.0.1:8765 (it opens by itself).

Only this computer can reach the page. Input folders are only read; everything is
written to the output folder chosen on the page.

Processing writes to a working copy (<output>/.cellpipe_work/<folder>); the page reviews and
adjusts that copy, and "Save" (step 4) copies it to <output>/<folder>. Plots use saved folders.
"""
import copy
import ctypes
import errno
import http.client
import io
import json
import mimetypes
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse



def still_loading(done, every=10):
    """Says in the terminal window that the app is still starting. The first time, the Mac or the virus scanner
    looks through the new libraries, which takes long and looks as if nothing happened."""
    t = time.monotonic()
    while not done.wait(every):
        print(f"  still loading, {time.monotonic() - t:.0f} seconds so far", flush=True)


_loaded = threading.Event()
if __name__ == "__main__":
    print("Loading the app. The first start after an install or update can take a minute or two.", flush=True)
    threading.Thread(target=still_loading, args=(_loaded,), daemon=True).start()

import numpy as np
import pandas as pd
from PIL import Image

from cellpipe import brightness, colonies, core, launcher, learn, old_thumbs, overview as overviews, particles_py, pipeline, report, survey, thumbs, updates, zstack

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
CONFIG = os.environ.get("CELLPIPE_CONFIG") or os.path.join(HERE, "app_config.json")   # last folders used on this computer
EXP_SETTINGS = "cellpipe_settings.json"            # per experiment, in its output folder
CHECKS = "cellpipe_checks.json"                    # which steps a person has looked at, per folder
SOURCE = "cellpipe_source.json"                    # which scan folder a results folder belongs to
FIGURE = "cellpipe_figure.json"                    # plot names, order, left-out folders and captures, labels
FACTS = "scan_facts.json"                         # what was read from the scans before, next to the settings of this computer
LEARNED = learn.path(CONFIG)                       # how the person on this Mac sets brightness (cellpipe/learn.py), the same
ADJUST = "cellpipe_adjustments.json"               # per-capture display ranges, per folder
WORK = ".cellpipe_work"                            # working copies, inside the output folder
def _results_home():
    """Where results go when none was chosen. Before 1.6.2 the app was "THB Confocal Process": a folder of that name
    stays in use, so results are never split over two folders or moved."""
    docs = os.path.join(os.path.expanduser("~"), "Documents")
    old = os.path.join(docs, "THB Confocal Process results")
    return old if os.path.isdir(old) else os.path.join(docs, "Microscopy Image Processing results")


RESULTS_HOME = os.environ.get("CELLPIPE_RESULTS_HOME") or _results_home()
PORT = int(os.environ.get("CELLPIPE_PORT", 8765))

lock = threading.Lock()
config = {"input": "", "output": "", "recent": []}     # recent: the experiments used here, see remember()
RECENT = 200         # how many of them are kept
job = {"running": False, "queue": [], "current": None, "done": [], "errors": {}, "step": 0, "steps": 0,
       "message": "", "started": None, "total": 0, "problem": ""}
layout_cache = {}    # (path, signature) -> (orientations, warnings, n)
stacks_only = set()  # queued folders whose captures are done: only their z-stacks are made
colony_jobs = {}     # queued folders whose colonies are to be found: {folder: {stack: edge}}
preview_cache = {}   # (path, file, kind, rot) -> jpeg bytes
map_cache = {}       # key -> overview.pictures(), the ones looked at last
map_lock = threading.Lock()      # one overview at a time: each takes about 1 GB of memory while it is read
adjust_lock = threading.Lock()
ij_engine = None


# ---------- config and settings

def load_config():
    try:
        config.update(json.load(open(CONFIG, encoding="utf-8")))
    except (OSError, ValueError):
        pass
    remember()


def write_json(path, data):
    """Written beside it first, so the file is never half there."""
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    os.replace(path + ".tmp", path)


def save_config():
    write_json(CONFIG, config)


def tidy(path):
    return os.path.expanduser(path or "").rstrip("/" + os.sep)


def answers(ask, wait=2):
    """ask(), or None if the drive doesn't answer in time: it must not keep anyone from opening other folders."""
    got = []
    t = threading.Thread(target=lambda: got.append(ask()), daemon=True)
    t.start()
    t.join(wait)
    return got[0] if got else None


def known(inp, out):
    """What is remembered of a pair of folders, or None."""
    return next((r for r in config["recent"] if r["input"] == inp and r["output"] == out), None)


def remember(**what):
    """Note something about the experiment that is open: when it was opened, how many of its folders are
    saved, that its results folder exists (made). Newest first."""
    inp, out = config["input"], config["output"]
    if not inp and not out:
        return
    e = known(inp, out) or dict(input=inp, output=out)
    if out and answers(lambda: os.path.isdir(out)):
        e["made"] = True
    e.update(what)
    config["recent"] = ([e] + [r for r in config["recent"] if r is not e and (r["input"], r["output"]) != (inp, out)])[:RECENT]


def results_gone():
    """The results folder was there before and isn't now: moved, renamed, or on a drive that isn't
    connected. Nothing is written then, so no second, empty one is made in its place."""
    return bool(config["output"]) and not os.path.isdir(config["output"]) and bool((known(config["input"], config["output"]) or {}).get("made"))


GONE = "The results folder isn't there any more. Choose it again on step 1."


def experiment():
    """A short name for the pair of folders that is open. The page sends it along, so a window that
    still shows another experiment can't change this one."""
    return _hash([config["input"], config["output"]])


def plain(e):
    """What went wrong, for someone who doesn't read Python."""
    if isinstance(e, (ValueError, ResultsProblem)):
        return str(e)
    if isinstance(e, survey.Offloaded):
        return "This scan is offloaded: only its name is on this computer. Download the scans on step 1."
    if isinstance(e, OSError):
        if e.errno == errno.ENOSPC:
            return "The disk with the results is full."
        if e.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
            return f"The app isn't allowed to write or read here: {e.filename or 'the results folder'}"
        if isinstance(e, core.Unread) and not results_gone():
            why = "They are offloaded and couldn't be downloaded. Check the internet connection, then try again." \
                if survey.is_offloaded(e.filename) else "Check their drive and the internet connection, then try again."
            return f"The results can't be read now. {why} Nothing was changed."
        if config["input"] and not os.path.isdir(config["input"]):
            return "The scans can't be read any more. Is their drive still connected?"
        if results_gone():
            return GONE
        long_one = next((f for f in (e.filename, getattr(e, "filename2", None)) if f and len(str(f)) >= MAX_PATH), None)
        if long_one and not long_paths_on():
            return TOO_LONG.format(path=long_one)
        if e.errno in (errno.EDEADLK, errno.ETIMEDOUT, errno.EIO):
            return f"A file can't be read now: {os.path.basename(str(e.filename or ''))}. Check the drive and the internet connection, then try again."
    return f"{type(e).__name__}: {e}"


def exp_settings():
    s = core.read_json(os.path.join(config["output"], EXP_SETTINGS)) if config["output"] else None
    try:
        return pipeline.settings_with_defaults(s)
    except (ValueError, TypeError, AttributeError, KeyError):
        return pipeline.settings_with_defaults()


def left_out(path):
    """Files of a scan folder that the user left out on step 1 or 2."""
    return exp_settings()["ignore"].get(called(path), [])


opened = [0]     # goes up when other folders are opened: what is still being read of the earlier ones stops
asked = [0]      # goes up each time folders are chosen: only the last choice counts
_called = {}     # path of a scan folder -> what it is called, see scans()


def called(path):
    return _called.get(path) or os.path.basename(path.rstrip("/"))


_recent = {}     # what -> (valid until, inputs, value)
_asking = {}     # (what, inputs) -> lock: asked for twice at the same time, it is looked up once


def recent(what, get):
    """get(), remembered for a second, or longer if it took long: one page load asks for the same thing once per
    folder, and looking through the files on an external drive each time is slow."""
    key = (config["input"], config["output"], json.dumps(exp_settings(), sort_keys=True))
    if len(_asking) > 200:
        _asking.clear()
    one = _asking.setdefault((what, key), threading.Lock())
    while not one.acquire(timeout=0.3):
        survey.check()
    try:
        until, k, v = _recent.get(what, (0, None, None))
        if k != key or time.monotonic() > until:
            t = time.monotonic()
            v = get()
            now = time.monotonic()
            _recent[what] = (now + max(1, min(30, 4 * (now - t))), key, v)
        return v
    finally:
        one.release()


def layout_kind():
    """'tube' or 'spots': what the user chose, else what the scans look like together."""
    return recent("layout", _layout_kind)


def _layout_kind():
    S = exp_settings()
    if S["layout"] != "auto":
        return S["layout"]
    folders = scans()
    if folders:
        return survey.detect_layout(folders, S["ignore"])
    for n in result_names():        # results only: as they were processed
        return ((read_info(review_dir(n)) or {}).get("settings") or {}).get("layout", "tube")
    return "tube"


def has_red():
    """Do the scans have a red channel? Without one there is stained area, but no live and dead."""
    return recent("red", _has_red)


def _has_red():
    folders = scans()
    if folders:
        return survey.has_red(folders, exp_settings()["ignore"])
    infos = [read_info(review_dir(n)) or {} for n in result_names()]
    return not infos or any("TRITC" in i.get("channels", ["TRITC"]) for i in infos)


def with_layout(S):
    """The settings with the layout and threshold that apply, to compare with what a folder was
    processed with, or to process it."""
    cut = S["threshold"] if S["threshold"] != "auto" else "image"
    return {**S, "layout": layout_kind(), "threshold": cut}


measured = {}        # (path, size) -> brightness.measure(): small, so it is kept
tried = {}           # numbers tried last -> {(path, size): (% stained, % dead, cutoffs)}
shown = {}           # (path, size) -> {channel: image}, for the few examples
measure_lock = threading.Lock()
reading = {"doing": "", "done": 0, "total": 0}      # how far each_image() is


def green_files():
    """{(folder, capture): path} of all captures with green, without the ones left out."""
    return {(n, os.path.splitext(os.path.basename(p))[0]): p for n, d in scans().items()
            for p in core.find_captures(d, left_out(d)) if "FITC" in survey.read(p).get("channels", [])}


def local_copies():
    """{(folder, capture): its turned image among the results}, where that was made from the scan as it is now.
    On this computer's disk, so reading all of them takes seconds; the scans are often on a slow drive."""
    out = {}
    for n, d in scans().items():
        info = read_info(review_dir(n)) or {} if config["output"] else {}
        made = {x[0]: x[1] for x in info.get("inputs") or []}
        for p in core.find_captures(d, left_out(d)):
            k = os.path.splitext(os.path.basename(p))[0]
            f = os.path.join(review_dir(n), "raw_oriented", k + ".tif") if made else ""
            if made.get(os.path.basename(p)) == os.path.getsize(p) and os.path.isfile(f):
                out[n, k] = f
    return out


def read_colors(p, copy=None):
    """{channel: image} of a capture, green and red only."""
    if copy:
        import tifffile
        names = [c for c in zstack.ORDER if c in survey.read(p)["channels"]]
        try:
            a = tifffile.imread(copy)
            if a.ndim == 3 and len(a) == len(names):
                return {c: x for c, x in zip(names, a) if c != "TD"}
        except (OSError, ValueError):
            pass            # being replaced, or damaged: the scan has it too
    return {c: x for c, x in core.load(p)[0].items() if c in ("FITC", "TRITC")}


def each_image(one, doing):
    """{key: one(key, path, its local copy)} for all captures, four at a time. Says how far it is."""
    files, copies = green_files(), local_copies()
    reading.update(doing=doing, done=0, total=len(files))

    def step(k):
        x = one(files[k], copies.get(k))
        with lock:
            reading["done"] += 1
        return k, x
    with ThreadPoolExecutor(4) as pool:
        return dict(pool.map(step, files))


def measure_green():
    """{(folder, capture): what is needed of it to choose a range}. Reads every image, once."""
    copies = local_copies()
    away = sum(k not in copies and (p, os.path.getsize(p)) not in measured and survey.is_offloaded(p) for k, p in green_files().items())
    if away:
        raise ValueError(f"{away} scan{'s are' if away > 1 else ' is'} offloaded. Download the scans first, at the top of this page.")

    def one(p, copy):
        key = (p, os.path.getsize(p))
        if key not in measured:
            measured[key] = brightness.measure(read_colors(p, copy)["FITC"])
        return measured[key]
    with measure_lock:
        return each_image(one, "Reading")


def example_image(folder, file):
    """{channel: image} of one capture, without the brightfield."""
    p = green_files()[folder, file]
    key = (p, os.path.getsize(p))
    a = shown.get(key)
    if a is None:
        a = read_colors(p, local_copies().get((folder, file)))
        with measure_lock:
            while len(shown) > 7:
                shown.pop(next(iter(shown)))
            shown[key] = a
    return a


def whole(x, what="Black and full"):
    """x as a whole number, with a message a person can use if it isn't one."""
    try:
        v = float(x)
        if v == int(v) and v >= 0:
            return int(v)
    except (TypeError, ValueError, OverflowError):
        pass
    raise ValueError(f"{what} must be a whole number." if what != "Black and full" else "Black and full must be whole numbers.")


def check_ranges(*ranges):
    for lo, hi in ranges:
        if not 0 <= lo < hi:
            raise ValueError("Black must be lower than full.")


def counted_masks(a, display, smallest, S):
    """{channel: (the pixels that count, the cutoff in % of the way from black to full, or None)}, as
    pipeline.render_capture does it: with Fiji's method for this image, or from the level the user set."""
    out = {}
    for c in ("FITC", "TRITC"):
        if c not in a:
            continue
        if S["threshold"] == "fixed":
            out[c] = brightness.mask(a[c], brightness.cutoff(display[c], S["count_from"][c]), smallest), S["count_from"][c]
        else:
            raw = S["threshold_on"] == "raw"
            m, level = particles_py.threshold_mask(a[c] if raw else core.to8(a[c], *display[c]))
            out[c] = brightness.mask(m, 0, smallest), None if raw or np.isnan(level) else 100 * level / 255
    return out


def counted_areas(display, smallest, S):
    """{(folder, capture): (% stained, % of the stained area that is dead or None, {channel: cutoff in %})}.
    Reads every image, unless these numbers are among the last ones tried."""
    def one(p, copy):
        key = (p, os.path.getsize(p))
        if key not in have:
            m = counted_masks(read_colors(p, copy), display, smallest, S)
            dead = m["TRITC"][0] if "TRITC" in m else None
            stained = m["FITC"][0] | dead if dead is not None else m["FITC"][0]
            n = int(stained.sum())
            have[key] = (100 * n / stained.size, 100 * float(dead.sum()) / n if n and dead is not None else None,
                         {c: x for c, (_, x) in m.items()})
        return have[key]
    which = json.dumps([display, smallest, S["threshold_on"], S["threshold"], S["threshold"] == "fixed" and S["count_from"]])
    with measure_lock:
        have = tried.pop(which, {})
        while len(tried) > 5:
            tried.pop(next(iter(tried)))
        tried[which] = have
        return each_image(one, "Counting in")


def asked_counting(q, S):
    """S with the way of counting that is being tried in the brightness window."""
    if q.get("how") not in (None, "image", "fixed"):
        raise ValueError("how must be image or fixed")
    share = {c: float(q[k]) if k in q else S["count_from"][c] for c, k in (("FITC", "cf"), ("TRITC", "rcf"))}
    check_shares(share)
    return {**S, "threshold": q.get("how") or with_layout(S)["threshold"], "count_from": share}


def check_shares(share):
    if not all(0 <= x < 100 for x in share.values()):
        raise ValueError("Counts from must be at least 0 and below 100%.")


def brightness_range(q):
    """What the brightness window on step 1 shows: the standard, and what the numbers asked for do. Standard
    is Fiji's method at the lab's ranges, the same for every experiment; scans without red get a suggested
    range, made from their images."""
    ms = measure_green()
    if not ms:
        raise ValueError("There is no image with green.")
    S, d = exp_settings(), pipeline.DEFAULTS
    best, small = (d["display"]["FITC"], d["min_size"]) if has_red() else (brightness.suggest(list(ms.values())), brightness.SMALLEST)
    if not has_red() and not S["range_set"]:        # nothing chosen yet
        S = {**S, "display": {**S["display"], "FITC": best}, "min_size": small}
    S = asked_counting(q, S)
    chans = {"FITC": ("lo", "hi"), **({"TRITC": ("rlo", "rhi")} if has_red() else {})}
    display = {c: [whole(q[k]) for k in ks] if all(k in q for k in ks) else S["display"][c] for c, ks in chans.items()}
    check_ranges(*display.values())
    smallest = whole(q.get("min", S["min_size"]), "The smallest colony")
    areas = counted_areas(display, smallest, S)
    dead = [x for _, x, _ in areas.values() if x is not None]
    spread = {}         # where Fiji's method put the cutoff: for 9 of 10 images it is in between
    for c in chans:
        levels = [x[c] for _, _, x in areas.values() if x.get(c) is not None]
        spread[c] = [round(float(v)) for v in np.percentile(levels, [5, 50, 95])] if levels else None
    share = S["count_from"]
    return dict(suggested=best, range=display["FITC"], smallest=smallest, suggested_smallest=small, n=len(ms),
                how=S["threshold"], suggested_how="image", level=share["FITC"], suggested_level=d["count_from"]["FITC"], spread=spread["FITC"],
                **(dict(red=display["TRITC"], suggested_red=d["display"]["TRITC"], redlevel=share["TRITC"],
                        suggested_redlevel=d["count_from"]["TRITC"], redspread=spread["TRITC"]) if has_red() else {}),
                stained=float(np.median([a for a, _, _ in areas.values()])), dead=float(np.median(dead)) if dead else None,
                emptied=sum(a == 0 for a, _, _ in areas.values()),
                hazy=[dict(folder=n, file=f) for (n, f), m in ms.items() if (p := areas[n, f][2].get("FITC")) is not None
                      and m["background"] > brightness.cutoff(display["FITC"], p)],
                examples=[dict(what=w, folder=n, file=f, stained=areas[n, f][0], dead=areas[n, f][1])
                          for w, (n, f) in brightness.examples(ms)])


def range_example(q):
    """One example as it would look at this range, or (counted) what would count: white, and magenta if dead."""
    a, S, smallest = example_image(q["folder"], q["file"]), exp_settings(), whole(q.get("min", 1), "The smallest colony")
    display = {"FITC": [whole(q["lo"]), whole(q["hi"])], **({"TRITC": [whole(q["rlo"]), whole(q["rhi"])]} if "rlo" in q and "TRITC" in a else {})}
    if q.get("counted") == "1":
        im = counted_colors({c: a[c] for c in display}, display, smallest, asked_counting(q, S))
    else:
        g = core.to8(a["FITC"], *display["FITC"])
        im = Image.fromarray(core.composite(g, core.to8(a["TRITC"], *display["TRITC"]) if "TRITC" in display else np.zeros_like(g)))
    side = 2048 if q.get("big") == "1" else pipeline.THUMB
    im.thumbnail((side, side))
    b = io.BytesIO()
    im.save(b, "PNG", compress_level=3)     # JPEG turns specks of a pixel or two gray
    return b.getvalue()


def counted_image(name, file):
    """What counted in one processed capture, as the summary has it: white, and magenta if dead."""
    import tifffile
    folder = review_dir(name)
    S = pipeline.settings_with_defaults((read_info(folder) or {}).get("settings"))
    t = pd.read_csv(os.path.join(folder, "summary.csv")).set_index("file").loc[file]
    a = tifffile.imread(os.path.join(folder, "raw_oriented", file + ".tif"))
    a = {c: a[i] for i, c in enumerate(("FITC", "TRITC")) if f"{('green', 'red')[i]}_display_lo" in t}
    display = {c: [int(t[f"{k}_display_lo"]), int(t[f"{k}_display_hi"])] for c, k in (("FITC", "green"), ("TRITC", "red")) if c in a}
    b = io.BytesIO()
    counted_colors(a, display, S["min_size"], S).save(b, "PNG")
    return b.getvalue()


DIM = (88, 108, 142)        # can be seen but doesn't count


def counted_colors(a, display, smallest, S):
    """What counts, as a picture: white, and magenta where it is dead. What can be seen in the image but
    doesn't count (too dim, or too small a piece) is grey-blue, darker where the image is darker."""
    m = {c: x for c, (x, _) in counted_masks(a, display, smallest, S).items()}
    dead = m.get("TRITC", np.zeros_like(m["FITC"]))
    seen = np.max([core.to8(a[c], *display[c]) for c in m], axis=0)
    out = (np.minimum(1, seen[..., None] / 80) * DIM).astype(np.uint8)
    out[m["FITC"]] = 255
    out[dead] = (255, 0, 255)
    return Image.fromarray(out)


def overview():
    """What the scans are and what looks unusual, with the user's decisions marked on each finding."""
    folders = scans()
    if not folders:
        return None
    S = exp_settings()
    o = survey.describe(folders, S["names"], S["layout"], S["ignore"], S["labels"])
    for name, fs in o["findings"].items():
        for f in fs:
            f["fine"] = f["id"] in S["fine"].get(name, [])
    o["chosen"] = S["layout"]
    return o


def change_setup(b):
    """Apply one choice from step 1 to the experiment's settings."""
    S = exp_settings()
    if "layout" in b:
        if b["layout"] not in ("auto", "tube", "spots"):
            raise ValueError("layout must be auto, tube or spots")
        S["layout"] = b["layout"]
    if "names" in b:
        if not isinstance(b["names"], dict) or any(r not in survey.ROLES for r in b["names"].values()):
            raise ValueError("bad name parts")
        S["names"] = {str(k): r for k, r in b["names"].items()}
    if "labels" in b:       # what was typed in, where it differs from what the names say
        if not isinstance(b["labels"], dict) or any(not isinstance(v, dict) for v in b["labels"].values()):
            raise ValueError("bad labels")
        read, S["labels"] = survey.read_names(list(scans()), S["names"])[0], {}
        for n, v in b["labels"].items():
            own = {k: " ".join(str(v[k]).split())[:60] for k in survey.FIELDS if k in v}
            own = {k: x for k, x in own.items() if n in read and x != read[n][k]}
            if own:
                S["labels"][n] = own
    if "range" in b:
        new = {"FITC": [whole(v) for v in b["range"]], **({"TRITC": [whole(v) for v in b["red"]]} if "red" in b else {})}
        check_ranges(*new.values())
        S["display"].update(new)
        if "how" in b:
            if b["how"] not in ("image", "fixed"):
                raise ValueError("how must be image or fixed")
            share = {**S["count_from"], **{c: float(b[k]) for c, k in (("FITC", "level"), ("TRITC", "redlevel")) if k in b}}
            check_shares(share)
            S.update(threshold=b["how"], count_from=share)
        S["range_set"] = not has_red() or new["FITC"] != pipeline.DEFAULTS["display"]["FITC"]
        S["min_size"] = whole(b.get("min_size", S["min_size"]), "The smallest colony")
    for key in ("ignore", "fine"):
        for one in b.get(key) if isinstance(b.get(key), list) else [b[key]] if key in b else []:
            folder, item = one.get("folder") or "", one.get("item")
            if (folder and folder not in scans()) or not isinstance(item, str):
                raise ValueError("bad folder")
            have = [x for x in S[key].get(folder, []) if x != item] + ([item] if one.get("on", True) else [])
            S[key][folder] = have
            if not have:
                del S[key][folder]
    save_exp_settings(S)


def results_owner(out):
    """The scan folder a results folder belongs to: from cellpipe_source.json, or else (results made
    before that file existed) from where its processed folders came from. None if it has no results."""
    s = core.read_json(os.path.join(out, SOURCE))
    if isinstance(s, dict) and s.get("input"):
        return s["input"]
    for ri in core.matching(out, "*", "run_info.json") + core.matching(out, WORK, "*", "run_info.json"):
        src = core.read_json(ri, {}).get("source")
        if src:
            return os.path.dirname(src.rstrip("/"))
    return None


def free_results(inp):
    """A results folder for these scans that no other experiment uses: next to them, as <scans>_processed, or in
    Documents if nothing can be made there (a read-only drive, the top of a drive)."""
    name = os.path.basename(inp)
    beside = os.path.join(os.path.dirname(inp), name + "_processed")
    if name and not os.path.ismount(inp):
        path = _free(beside, inp, "_")
        if can_make(path):
            return path
    return _free(os.path.join(RESULTS_HOME, name or "Scans"), inp, " ")


def _free(first, inp, sep):
    n, path = 1, first
    while os.path.exists(path):
        try:
            owner = results_owner(path)
        except OSError:
            owner = "?"         # can't be read now: somebody's
        if owner and (same_folder(owner, inp) or moved_along(owner, inp, path)) \
                or not owner and os.path.isdir(path) and not os.listdir(path):
            break
        n, path = n + 1, f"{first}{sep}{n + 1}"
    return path


def moved_along(owner, inp, out):
    """Results next to their scans that were made while the drive had another name (another computer): the scans
    aren't where the results say, but ones with the same name are right beside them."""
    return not os.path.isdir(owner) and re.split(r"[\\/]", owner.rstrip("\\/"))[-1] == os.path.basename(inp) \
        and same_folder(os.path.dirname(out), os.path.dirname(inp))


def can_make(path):
    """Can this folder be written? Tried, because permissions alone don't tell on network and Windows drives."""
    try:
        if os.path.isdir(path):
            return os.access(path, os.W_OK)
        os.mkdir(path)
        os.rmdir(path)
        return True
    except OSError:
        return False


def same_folder(a, b):
    return os.path.realpath(os.path.expanduser(a)).rstrip("/") == os.path.realpath(os.path.expanduser(b)).rstrip("/")


def claim_results():
    """Note in the results folder which scan folder it is for."""
    if config["input"] and config["output"]:
        os.makedirs(config["output"], exist_ok=True)
        write_json(os.path.join(config["output"], SOURCE), {"input": config["input"], "name": os.path.basename(config["input"])})
        if not (known(config["input"], config["output"]) or {}).get("made"):
            remember()
            save_config()


RECYCLE = ("Add-Type -AssemblyName Microsoft.VisualBasic; $p = $env:CELLPIPE_TRASH; "
           "if (Test-Path -LiteralPath $p -PathType Container) "
           "{ [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($p, 'OnlyErrorDialogs', 'SendToRecycleBin') } "
           "else { [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($p, 'OnlyErrorDialogs', 'SendToRecycleBin') }")


def trash(path):
    """Move a file to the Trash (Recycle Bin on Windows) instead of deleting it."""
    if platform.system() == "Windows":
        # The path goes in through the environment, never into the command's text, so no name can break or change it
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", RECYCLE], check=True,
                       env={**os.environ, "CELLPIPE_TRASH": os.path.abspath(path)}, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return
    if platform.system() != "Darwin" and shutil.which("gio"):
        subprocess.run(["gio", "trash", path], check=True)
        return
    bin_ = os.path.expanduser("~/.Trash" if platform.system() == "Darwin" else "~/.local/share/Trash/files")
    os.makedirs(bin_, exist_ok=True)
    base, ext = os.path.splitext(os.path.basename(path))
    dest, i = os.path.join(bin_, base + ext), 1
    while os.path.exists(dest):
        dest, i = os.path.join(bin_, f"{base} {i}{ext}"), i + 1
    shutil.move(path, dest)


def load_figure():
    f = core.read_json(os.path.join(config["output"], FIGURE))
    return f if isinstance(f, dict) else {}


def clean_figure(b):
    """Keep only well-formed figure settings: short strings, in the expected shapes."""
    t = lambda v: isinstance(v, str) and 0 < len(v) <= 200
    maps = {k: {a: v.strip() for a, v in (b.get(k) or {}).items() if t(a) and isinstance(v, str) and len(v) <= 200
                and (v.strip() or k == "leave_out")}
            for k in ("names", "leave_out", "labels", "titles") if isinstance(b.get(k) or {}, dict)}
    lists = {k: [v for v in (b.get(k) or []) if t(v)][:2000]
             for k in ("order", "hide", "hide_conditions") if isinstance(b.get(k) or [], list)}
    cols = b.get("colors") if isinstance(b.get("colors"), dict) else {}
    cols = {c: {ch: h.lower() for ch, h in v.items() if ch in ("live", "dead") and isinstance(h, str)
                and re.fullmatch(r"#[0-9a-fA-F]{6}", h)} for c, v in cols.items() if t(c) and isinstance(v, dict)}
    cols = {"colors": {c: v for c, v in cols.items() if v}}
    return {k: v for k, v in {**maps, **lists, **cols}.items() if v}


def save_exp_settings(s):
    os.makedirs(config["output"], exist_ok=True)
    write_json(os.path.join(config["output"], EXP_SETTINGS), pipeline.settings_with_defaults(s))


def java_available():
    try:
        import importlib.util
        if importlib.util.find_spec("imagej") is None:   # the optional Fiji engine is not installed
            return False
        from cellpipe import particles_ij
        return bool(particles_ij._find_java21())
    except Exception:
        return False


def inside(child, parent):
    """Is child parent or in it? Also if one of them is typed with other capitals, which is the same folder on most disks."""
    child, parent = os.path.realpath(child), os.path.realpath(parent)
    if child == parent or child.startswith(parent + os.sep):
        return True
    while os.path.exists(parent):
        if os.path.exists(child) and os.path.samefile(child, parent):
            return True
        if os.path.dirname(child) == child:
            break
        child = os.path.dirname(child)
    return False


def scans_in(folder):
    """A scan in this folder or in the folders in it, or None."""
    return next((p for p in core.matching(folder, "*.[nN][dD]2") + core.matching(folder, "*", "*.[nN][dD]2")), None)


def load_checks():
    c = core.read_json(os.path.join(config["output"], CHECKS))
    return c if isinstance(c, dict) else {}


def _hash(x):
    import hashlib
    return hashlib.sha1(json.dumps(x).encode()).hexdigest()[:12]


def check_token(step, path, info):
    """A mark counts only for what was looked at: the same input files, by name, size and time taken
    (positions), or the same processing run (images and counts). Without the scans (results
    only) the files are the ones recorded when the folder was processed."""
    if step == "positions":
        sig = pipeline.inputs_signature(path, left_out(path)) if path else (info or {}).get("inputs") or []
        # the layout is part of what was confirmed (left out for tube cuts: older marks don't have it)
        hand = by_hand(called(path)) if path else {}
        return _hash([[*x[:2], *x[3:4]] for x in sig] + (["spots"] if layout_kind() == "spots" else []) + ([hand] if hand else []))
    return (info or {}).get("finished")


def check_ok(step, mark, path, info):
    """Does a stored mark still count? Marks of earlier versions, made another way, do while the files are unchanged."""
    if not mark:
        return False
    if mark == check_token(step, path, info):
        return True
    if step == "positions":
        sig = pipeline.inputs_signature(path, left_out(path)) if path else (info or {}).get("inputs") or []
        if path and by_hand(called(path)):
            return False
        # marks from before the time a scan was taken was part of them, and older ones with the modification time
        spots = ["spots"] if layout_kind() == "spots" else []
        return mark == _hash([list(x[:2]) for x in sig] + spots) or not spots and mark == _hash([list(x[:3]) for x in sig])
    return False


def numbers(path):
    """A results table as text, without the columns that only older or newer versions of the app write."""
    t = pd.read_csv(path, dtype=str, keep_default_na=False)
    return t.drop(columns=[c for c in t if c.endswith("_background_top") or c == "set_by_hand" and not t[c].any()]).to_csv(index=False)


def what_was_checked(folder):
    """What "images and counts" were checked on step 3, for each image: its numbers, how it is shown, and what a
    z-stack sum is made of. None if it can't be read."""
    info = read_info(folder)
    try:
        out = {}
        for f in ("summary.csv", "area_profile.csv"):
            t = pd.read_csv(io.StringIO(numbers(os.path.join(folder, f))), dtype=str, keep_default_na=False)
            for r in t.to_dict("records"):
                out.setdefault(r["file"], []).append(r)
    except (OSError, ValueError, KeyError):
        return None
    if not info:
        return None
    for rows in out.values():       # folders from before images had their own ranges used the experiment's
        if "green_display_lo" not in rows[0]:
            rows.append((info.get("settings") or {}).get("display"))
    out.update({z["file"]: [{k: v for k, v in z.items() if k != "colonies"}] for z in info.get("zstacks") or [] if z.get("file")})
    return out


def keep_checks(name, before, was, now, open_=None):
    """After a folder was processed again or an image adjusted: images that are the same stay looked at, and the
    folder stays checked if all of them are. open_: the image on the screen, which is being looked at."""
    after = what_was_checked(work_dir(name))
    if not before or not was or not after:
        return
    changed = {f for f in set(before) | set(after) if before.get(f) != after.get(f)}
    with lock:
        c = load_checks()
        m = c.get(name)
        if not m:
            return
        if m.get("images") == was:
            m["images"] = now
            if changed:
                m.update(images=None, images_at=None, recheck=sorted(changed))
        elif m.get("recheck"):
            m["recheck"] = sorted(changed | set(m["recheck"]))
        seen = m.get("seen") or {}
        if seen.get("token") == was:
            m["seen"] = {"token": now, "files": [f for f in seen.get("files", []) if f in after and (f not in changed or f == open_)]}
        write_json(os.path.join(config["output"], CHECKS), c)


# ---------- scan folders

def scans():
    """Scan folders in the input folder: {name: path}. Empty if there is none, if it isn't connected, or if its
    scans are offloaded and were never read: then about_scans() says so."""
    root = config["input"]
    if not root or not os.path.isdir(root):
        return {}
    found = look_for_scans()["found"]
    _called.update({p: n for n, p in found.items()})
    return dict(found)


def look_for_scans():
    """{"found": {name: path}, "away": how many scans are offloaded, "problem": why the folder can't be read}"""
    root = config["input"]

    def look():
        away = {}
        found = pipeline.find_scan_folders(root, away)
        survey.keep_facts(os.path.join(os.path.dirname(CONFIG), FACTS))
        return dict(found=found, away=away, problem="")
    try:
        return recent("scans", look)
    except core.Unread:
        raise           # the results, not the scans
    except OSError as e:
        if not os.path.isdir(root):
            return dict(found={}, away={}, problem="")      # removed, or its drive pulled out, while it was read
        if isinstance(e, FileNotFoundError):
            raise
        refused = e.errno in (errno.EACCES, errno.EPERM) and platform.system() == "Darwin"
        return dict(found={}, away={}, problem="macOS doesn't let the app read this folder. Allow it in System Settings, Privacy & Security, "
                    "Files and Folders, for Terminal." if refused else plain(e))


def about_scans():
    """For the page: how many scans are offloaded, and why the scan folder can't be read."""
    s = look_for_scans() if config["input"] and os.path.isdir(config["input"]) else {}
    return dict(offloaded=s["away"] if s.get("away", {}).get("n") else None, scans_problem=s.get("problem", ""))


def download_scans():
    """Download all offloaded scans of the experiment. Returns how many couldn't be."""
    survey.downloads(True)
    survey.doing("look")
    files = survey.offloaded_files(pipeline._folders_with_scans(config["input"]))
    got = survey.side_by_side(survey.fetch, files, "download", 4)
    _recent.clear()
    return len(files) - sum(map(bool, got))


def bring(name, path, progress):
    """Download what is offloaded of a folder that is processed."""
    away = [p for p in survey.offloaded_files([path]) if os.path.splitext(os.path.basename(p))[0] not in left_out(path)
            and survey.read(p)["kind"] in ("image", "stack")]
    for i, p in enumerate(away):
        progress(i, len(away), f"downloading scan {i + 1} of {len(away)}")
        try:
            survey.fetch(p)
        except OSError as e:
            raise ValueError(f"{os.path.basename(p)} is offloaded and couldn't be downloaded. "
                             "Check the internet connection, then process this folder again.") from e


_files = {"at": 0, "root": None, "state": None}


def files_now():
    """Changes when scans are added, removed or replaced while the page is open. Looked up every 8 seconds at
    most, and not while processing, when the drive is busy."""
    root = config["input"]
    if job["running"] or not root or not os.path.isdir(root):
        return None
    if _files["root"] != root or time.monotonic() - _files["at"] > 8:
        _files.update(root=root, state=pipeline.scans_state(root), at=time.monotonic())
    return _files["state"]


def has_results(out):
    return os.path.isdir(out) and bool(core.matching(out, "*", "run_info.json") or core.matching(out, WORK, "*", "run_info.json"))


def result_names():
    """Folders the results folder has results for (saved, or a working copy)."""
    if not config["output"] or not os.path.isdir(config["output"]):
        return []
    names = {os.path.basename(os.path.dirname(r)) for r in
             core.matching(config["output"], "*", "run_info.json") + core.matching(config["output"], WORK, "*", "run_info.json")}
    return sorted(names, key=core.natural_key)


def results_only():
    """No scans to read (not chosen, not connected, or none found) but results to look at: the
    app shows the results read-only and can't process, adjust, check or save."""
    return not scans() and bool(result_names())


def shown_settings():
    """The settings, and without the scans those that the results were made with, if they all have the same."""
    S = exp_settings()
    if results_only():
        made = [pipeline.settings_with_defaults((read_info(review_dir(n)) or {}).get("settings")) for n in result_names()]
        for k in ("threshold", "count_from", "threshold_on", "display", "min_size"):
            if made and all(m[k] == made[0][k] for m in made):
                S[k] = made[0][k]
    return S


PLAIN_NAME = re.compile(r"(Captured|Large Image|Snap|Untitled)?[ _-]*\d*", re.I)      # the microscope's own names say nothing


def known_names():
    """Names that say which experiment this is, to leave out of a problem report, and what to write instead."""
    names = set(result_names()) | set(scans())
    for r in [config] + config["recent"]:
        names |= {os.path.basename(str(r.get(k) or "").rstrip("/")) for k in ("input", "output")}
    out = {n: "(folder)" for n in names}
    for n, path in scan_folders().items():
        try:
            files = set(survey.files(path)) if path else {r["file"] for r in pd.read_csv(os.path.join(review_dir(n), "summary.csv"), dtype=str).to_dict("records")}
        except (OSError, ValueError, KeyError):
            continue
        out.update({f: "(scan)" for f in files if not PLAIN_NAME.fullmatch(f)})
    return out


def about_or_not():
    try:
        return about_this()
    except OSError as e:
        return [f"The results can't be read: {type(e).__name__}"]


def about_this():
    """The open experiment in a few lines, without names."""
    if not config["input"] and not config["output"]:
        return ["No folders chosen"]
    S, names = shown_settings(), scan_folders()
    d = S["display"]
    return [f"{len(names)} scan folder{'' if len(names) == 1 else 's'}, {'results only, ' if results_only() else ''}"
            f"{'separate places' if layout_kind() == 'spots' else 'tube cuts'}, {'green and red' if has_red() else 'green only'}",
            f"Green {d['FITC'][0]} to {d['FITC'][1]}" + (f", red {d['TRITC'][0]} to {d['TRITC'][1]}" if has_red() else "") +
            f", smallest colony {S['min_size']} px, {pipeline.counted_by(S, has_red())}"]


def about_folder(name, file=None):
    """What is needed to trace a problem with one scan folder: its state, what is flagged, how each scan was
    placed and turned (relative to the first, so not where on the stage), and how the open image is shown.
    No counts or other results: those are the user's to publish."""
    path = scan_folders().get(name)
    if name not in scan_folders():
        return []
    try:
        ori, warnings, n = layout(path, name)
        row = folder_row(name, path)
        out = [f"{n} images, {row['status']}, {'saved' if row['saved'] == 'saved' else 'not saved' if row['saved'] == 'none' else 'changed since saved'}"
               + (f", needs processing again: {', '.join(row['why'])}" if row["why"] else "") + (", being processed" if job["current"] == name else "")]
        if name in job["errors"]:
            out.append("Failed: " + job["errors"][name])
        found = ((overview() or {}).get("findings") or {}).get(name, []) if path else []
        out += [f"Flagged: {w}" for w in warnings[:6]] + [f"Unusual: {f['text']}" for f in found[:4]]
        info = read_info(review_dir(name)) or {}
        if file:
            s = os.path.join(review_dir(name), "summary.csv")
            r = next((r for r in pd.read_csv(s).to_dict("records") if r["file"] == file), None) if os.path.isfile(s) else None
            z = next((z for z in info.get("zstacks") or [] if z["file"] == file), None)
            if r:
                show = [f"{c} {r[c + '_display_lo']:g} to {r[c + '_display_hi']:g}, counted above {r[c + '_threshold']:g}" for c in ("green", "red")
                        if pd.notna(r.get(c + "_display_lo")) and pd.notna(r.get(c + "_threshold"))]
                out.append(f"Open image: {'; '.join(show)}; {r['width_px']} x {r['height_px']} px" +
                           (f"; flagged: {r['qc_flags']}" if pd.notna(r.get("qc_flags")) else ""))
            elif z:
                out.append("Open z-stack: " + (z.get("error") or f"{z['slices']} slices, turned {z['rotation_ccw_deg']}, shown {json.dumps(z['display'])}"))
        if path and ori:
            ims = {f: m for f, m in survey.files(path).items() if f in ori}
            first = min(ims.values(), key=lambda m: (m["when"] is None, m["when"])) if ims else None
            for i, f in enumerate(sorted(ims, key=core.natural_key)[:24]):
                shown = f if PLAIN_NAME.fullmatch(f) else f"scan {i + 1}"
                m, o = ims[f], ori[f]
                t = f", {(m['when'] - first['when']).total_seconds() / 60:.0f} min" if m["when"] and first["when"] else ""
                out.append(f"{shown}: x {(m['x'] - first['x']) / 1000:.2f}, y {(m['y'] - first['y']) / 1000:.2f} mm{t}, cut {o['cut'] + 1}, turned {o['rot']}"
                           + ("" if o["use"] else ", not used"))
        return out
    except Exception as e:      # a report must also work when the folder is what is broken
        return [f"The folder could not be read: {type(e).__name__}: {e}"]


def scan_folders():
    """{name: path} of the folders the app works with. Results only: {name: None}."""
    s = scans()
    if s or not config["output"]:
        return s
    return {n: None for n in result_names()}


def results_layout(name):
    """What layout() gives, from a processed folder's own files (when the scans aren't here)."""
    rd = review_dir(name)
    s = pd.read_csv(os.path.join(rd, "summary.csv"))
    info = read_info(rd) or {}
    v = lambda x, d: d if x is None or (isinstance(x, float) and np.isnan(x)) else x
    ori = {r["file"]: dict(cut=int(v(r["cut"], -1)), rot=int(v(r["rotation_ccw_deg"], 0)), angle=0.0, exact=0.0,
                           dx=0.0, dy=0.0, use=bool(r["use"]), retake_of=str(v(r["retake_of"], "")),
                           flags=str(v(r["layout_flags"], "")))
           for r in s.to_dict("records")}
    return ori, list(info.get("layout_warnings") or []), len(s)


def layout(path, name=None):
    if path is None:
        return results_layout(name)
    out, kind = left_out(path), layout_kind()
    return pipeline.check_layout(path, kind, out, by_hand(called(path)))


def by_hand(name):
    """What was decided for single scans of a folder on step 2: {name: {"size", "turn", "use"}}."""
    return exp_settings()["scans"].get(name) or {}


def parse_name(name):
    """Condition, sample (or replicate), day and position, read from all folder names together."""
    S = exp_settings()
    read = lambda: survey.read_names(list(scan_folders()), S["names"], S["labels"])[0]
    return recent("names", read).get(name) or read()[name]      # read again for a folder that was just added


def out_dir(name):
    """The saved results of a folder."""
    return os.path.join(config["output"], name)


def work_dir(name):
    """The working copy that steps 2-3 review and adjust."""
    return os.path.join(config["output"], WORK, name)


def review_dir(name):
    """What the page shows: the working copy if there is one, else the saved folder."""
    w = work_dir(name)
    return w if os.path.exists(os.path.join(w, "run_info.json")) else out_dir(name)


def load_adjustments():
    a = core.read_json(os.path.join(config["output"], ADJUST))
    return a if isinstance(a, dict) else {}


def save_adjustments(a):
    write_json(os.path.join(config["output"], ADJUST), a)


def read_info(d):
    return core.read_json(os.path.join(d, "run_info.json"))


def saved_state(name, path, S, status, info):
    """'none' (never saved), 'saved' (the results folder has what is reviewed), 'unsaved'
    (the working copy is newer) or 'outdated' (saved with other settings or files)."""
    final = read_info(out_dir(name))
    if not final:
        return "none"
    if review_dir(name) == out_dir(name):
        return "saved" if status == "done" else "outdated"
    if final.get("saved_token") == pipeline.work_token(info):
        return "saved"
    return "unsaved"


def unsaved_changes(name, info):
    """What differs between the working copy and the saved results: "counts" (what the plots are made of),
    "brightness" (of the images), "stacks" (the z-stack sums) and "colonies" (found in them)."""
    work, final, saved = review_dir(name), out_dir(name), read_info(out_dir(name)) or {}

    def table(d, f):
        try:
            return numbers(os.path.join(d, f))
        except (OSError, ValueError):
            return None

    def stacks(i):
        return [{k: v for k, v in z.items() if k != "colonies"} for z in i.get("zstacks") or []]

    def found(i):
        return [{k: v for k, v in (z.get("colonies") or {}).items() if k != "made"} for z in i.get("zstacks") or []]
    shown = lambda i: ((i.get("settings") or {}).get("display"), i.get("adjusted") or {})
    return [what for what, differs in (
        ("counts", any(table(work, f) != table(final, f) for f in ("summary.csv", "area_profile.csv"))),
        ("brightness", shown(info) != shown(saved)), ("stacks", stacks(info) != stacks(saved)),
        ("colonies", found(info) != found(saved))) if differs]


def adjust_images(name, files, ranges, open_, how=None):
    """Brightness and contrast of captures of a folder (None: all of them), ranges None = the experiment's. Redoes
    their counts in the working copy, and keeps what was checked where nothing changed. how: {file: what to record
    with its range}, for a suggestion accepted; else the range counts as set by hand."""
    S = exp_settings()
    with adjust_lock:
        before = what_was_checked(review_dir(name))
        w = ensure_work(name)
        if files is None:
            files = list(pd.read_csv(os.path.join(w, "summary.csv"))["file"])
        adj = load_adjustments()
        for fn in files:
            t = time.time()
            pipeline.adjust_capture(w, fn, ranges, S, engine(S), (how or {}).get(fn) if ranges else None)
            took.append(time.time() - t)
            del took[:-20]
            if ranges:
                adj.setdefault(name, {})[fn] = {**ranges, **((how or {}).get(fn) or {})}
            else:
                adj.get(name, {}).pop(fn, None)
        if not adj.get(name):
            adj.pop(name, None)
        save_adjustments(adj)
        run = (read_info(w) or {}).get("finished")
        keep_checks(name, before, run, run, open_)


took = []           # seconds the last adjustments of a capture took, for how long more of them will take


def adjust_stack(name, file, ranges):
    """Brightness and contrast of one z-stack sum, ranges None = standard."""
    with adjust_lock:
        e = zstack.adjust(ensure_work(name), file, ranges)
        adj = load_adjustments()
        if e["adjusted"]:
            adj.setdefault(name, {})[file] = e["display"]
        else:
            adj.get(name, {}).pop(file, None)
            if not adj.get(name):
                adj.pop(name, None)
        save_adjustments(adj)


# ---------- learning how the person sets brightness (cellpipe/learn.py). Never while a folder is processed, and a
# problem here never stops an adjustment.

_measured = {}      # (raw file, its time) -> measurements of its channels


def learn_image(name, file):
    """(about, measurements, ranges now) of one processed capture, or None (a z-stack, or not processed)."""
    rd = review_dir(name)
    try:
        s = pd.read_csv(os.path.join(rd, "summary.csv"))
    except (OSError, ValueError):
        return None
    r = s[s["file"].astype(str) == file]
    raw = os.path.join(rd, "raw_oriented", file + ".tif")
    if not len(r) or not os.path.isfile(raw):
        return None
    r, S = r.iloc[0], exp_settings()
    chans = ["FITC"] + (["TRITC"] if pd.notna(r.get("red_count")) else [])
    now = {c: [int(r[f"{k}_display_lo"]), int(r[f"{k}_display_hi"])] if pd.notna(r.get(f"{k}_display_lo")) else list(S["display"][c])
           for c, k in (("FITC", "green"), ("TRITC", "red")) if c in chans}
    key = (raw, os.path.getmtime(raw), json.dumps(S["display"]))
    if key not in _measured:
        import tifffile
        a = tifffile.imread(raw)
        if len(_measured) > 400:
            _measured.clear()
        _measured[key] = {c: learn.measure(a[i], S["display"][c]) for i, c in enumerate(chans)}
    about = dict(layout=layout_kind(), red=has_red(), scanned=str(r.get("acquired") or "")[:10] or None)
    path = scan_folders().get(name)
    try:
        m = survey.read(os.path.join(path, file + ".nd2")) if path else {}
        about.update(gain=m.get("gain") or None, laser=m.get("laser") or None)
    except (OSError, ValueError, KeyError):
        pass
    return about, _measured[key], now


def learn_here(name):
    """Can the app learn from this folder now: an experiment is open, the folder is processed and not being processed."""
    path = scan_folders().get(name)
    if not config["output"] or not path or results_only():
        return False
    with lock:
        if job["current"] == name or name in job["queue"]:
            return False
    return pipeline.folder_status(path, review_dir(name), with_layout(exp_settings()))[0] == "done"


def learn_exp():
    return tidy(config["output"])


def learn_suggest(name, file, shown=True):
    """The guess for an image on step 3, made now and kept, before the person changes it; and the suggestion, if the app
    is sure enough. shown=False: for an image not on the screen, see learn.guess. With suggestions off the guess is
    still made (the app learns quietly, see learn.LEARN_WHEN_OFF), and nothing is suggested."""
    on = learn.load(LEARNED)["on"]
    if not learn_here(name) or not (on or learn.LEARN_WHEN_OFF):
        return dict(on=on, suggestion=None)
    got = learn_image(name, file)
    if not got:
        return dict(on=on, suggestion=None)
    about, feats, now = got
    learn.guess(LEARNED, learn_exp(), about, f"{name}/{file}", feats, shown)
    return dict(on=on, suggestion=learn.suggestion(LEARNED, learn_exp(), f"{name}/{file}", now) if on else None)


def learn_record(name, file, ranges, kind):
    """A choice made on step 3: ranges the image has now (None: the standard)."""
    try:
        got = learn_image(name, file)
        if not got:
            return
        about, feats, now = got
        std = exp_settings()["display"]
        learn.record(LEARNED, learn_exp(), about, f"{name}/{file}", {c: ((ranges or std)[c], std[c]) for c in now}, kind, feats)
    except Exception:       # learning is never worth a failed adjustment
        traceback.print_exc()


def learn_left(name):
    """The folder was marked checked: the images looked at and left as they were count as chosen as they are."""
    try:
        if not learn_here(name):
            return
        std = exp_settings()["display"]
        for key in learn.seen_but_not_set(LEARNED, learn_exp()):
            n, f = key.split("/", 1)
            if n == name:
                got = learn_image(name, f)
                if got:
                    learn.record(LEARNED, learn_exp(), got[0], key, {c: (r, std[c]) for c, r in got[2].items()}, "left")
    except Exception:
        traceback.print_exc()


def learn_status():
    return dict(learn.status(LEARNED, learn_exp()), experiment=os.path.basename(learn_exp()))


def take_suggestion(name, file, open_):
    """The app's own suggestion for one capture applied, as a slider let go would be, and recorded as suggested (in
    run_info, so the methods text counts it, and in what was learned, which doesn't learn from it). False if it has
    none (any more). /api/adjust with "suggested", and each capture of suggest_more()."""
    got = learn_here(name) and learn_image(name, file)
    sug = got and learn.suggestion(LEARNED, learn_exp(), f"{name}/{file}", got[2])
    if not sug:
        return False
    S = exp_settings()
    ranges = {c: [int(r[0]), int(r[1])] for c, r in {**got[2], **{c: s["range"] for c, s in sug.items()}}.items()
              if c in (("FITC", "TRITC") if has_red() else ("FITC",))}
    if ranges == {c: list(S["display"][c]) for c in ranges}:
        return False
    how = {file: dict(source="suggested", suggested={c: {k: s[k] for k in ("method", "brightness", "contrast", "from", "before", "gap", "threshold")}
                                                     for c, s in sug.items()}, window=learn.WINDOW)}
    adjust_images(name, [file], ranges, open_, how)
    learn_record(name, file, ranges, "suggested")
    return True


def learn_unaccept(name, file):
    """A suggestion taken was undone: as if it had never been taken, so it can be suggested again."""
    try:
        learn.unaccept(LEARNED, learn_exp(), f"{name}/{file}")
    except Exception:
        traceback.print_exc()


# Suggestions for more captures at once: each capture gets its own suggestion, one after the other, as one job beside
# processing (never at the same time).
more = {"running": False, "done": 0, "total": 0, "used": 0, "current": None, "problem": "", "folders": []}


def more_candidates(only=None):
    """Every capture of the processed folders (only: of these) that has a suggestion of its own now and wasn't set
    by hand or taken from a suggestion already: [{folder, file, checked, brightness}]. Asking makes the app's guess for
    each capture never shown, and keeps it, as showing it would; guesses don't depend on each other, so all are made
    before any is used."""
    if not config["output"] or results_only() or not learn.load(LEARNED)["on"]:
        return []
    out, S = [], with_layout(exp_settings())
    adj = load_adjustments()
    checks = load_checks()
    for name, path in sorted(scan_folders().items(), key=lambda x: core.natural_key(x[0])):
        if only is not None and name not in only or not learn_here(name):
            continue
        info = pipeline.folder_status(path, review_dir(name), S)[1]
        checked = check_ok("images", (checks.get(name) or {}).get("images"), path, info)
        try:
            files = [str(f) for f in pd.read_csv(os.path.join(review_dir(name), "summary.csv"), dtype={"file": str})["file"]]
        except (OSError, ValueError, KeyError):
            continue
        for f in files:
            if f in (adj.get(name) or {}):
                continue        # set by hand (or used for all captures, or taken from a suggestion): left as it is
            sug = learn_suggest(name, f, shown=False)["suggestion"]
            if sug:
                out.append(dict(folder=name, file=f, checked=checked, brightness=[s["brightness"] for s in sug.values()]))
    return out


def more_scopes(name):
    """What "Use for more captures" offers, with counts: the rest of this folder, every capture in folders not checked
    yet, the whole experiment."""
    c = more_candidates()

    def scope(rows):
        b = [x for r in rows for x in r["brightness"]]
        return dict(n=len(rows), folders=sorted({r["folder"] for r in rows}, key=core.natural_key),
                    checked=sum(1 for r in rows if r["checked"]), checked_folders=len({r["folder"] for r in rows if r["checked"]}),
                    brightness=[min(b), max(b)] if b else None)
    return dict(folder=scope([r for r in c if r["folder"] == name]), unchecked=scope([r for r in c if not r["checked"]]),
                all=scope(c), each=round(float(np.median(took)) if took else 2.0, 2), job=copy.deepcopy(more))


def suggest_more(rows):
    """The job: each capture gets its own suggestion, as /api/adjust with "suggested" does for one."""
    try:
        for r in rows:
            with lock:
                more.update(current=f"{r['folder']} · {r['file']}")
            try:
                if take_suggestion(r["folder"], r["file"], None):
                    with lock:
                        more["used"] += 1
                        if r["folder"] not in more["folders"]:
                            more["folders"].append(r["folder"])
            except ValueError:
                pass
            with lock:
                more["done"] += 1
    except Exception as e:
        traceback.print_exc()
        with lock:
            more["problem"] = plain(e)
    finally:
        with lock:
            more.update(running=False, current=None)


def image_names(d):
    """The images and z-stack sums of a processed folder."""
    try:
        names = set(pd.read_csv(os.path.join(d, "summary.csv"), usecols=["file"], dtype=str)["file"])
    except (OSError, ValueError):
        names = set()
    return names | {z["file"] for z in (read_info(d) or {}).get("zstacks") or [] if z.get("file")}


def stack_channel(base, rest):
    """images/SUM_x_green.png or _red.png of a z-stack sum made before 1.6.1, drawn from its sums; else None."""
    m = re.fullmatch(r"images/(SUM_.+)_(green|red)\.png", rest)
    entry = m and next((z for z in (read_info(base) or {}).get("zstacks") or [] if z.get("file") == m[1] and not z.get("error")), None)
    c = m and {"green": "FITC", "red": "TRITC"}[m[2]]
    if not entry or c not in entry.get("channels", ()) or c not in (entry.get("display") or {}):
        return None
    try:
        return zstack.channel_png(base, entry, c)
    except (OSError, ValueError):
        return None


def image_of(path, names):
    """Which image a file of a results folder belongs to, or None for the tables."""
    stem = os.path.splitext(os.path.basename(path))[0]
    ends = ("_composite_brightfield", "_composite", "_green", "_red", "_brightfield", "_outlines", "_C1", "_C2", "_TD")    # now, and before 1.6
    for s in (stem, *(stem[:-len(e)] for e in ends if stem.endswith(e))):
        if s in names:
            return s
    return None


# what a capture's row tells, compared between the saved results and the ones not saved yet
NUMBERS = ("green_count", "red_count", "stained_density_pct", "live_density_pct", "dead_density_pct", "dead_fraction_pct", "green_threshold", "red_threshold")


def differences(name):
    """Image by image, what the results not saved yet change from the saved ones: [{file, stack, change: "changed",
    "added" or "removed", display: [saved, now], use: [saved, now], numbers: [[key, saved, now]], turned: [saved, now]
    degrees, colonies: [saved, now] how many, undo}]. Empty if the folder was never saved or has nothing new. undo: only brightness and contrast differ, so
    the image can be put back as it was saved."""
    work, final = review_dir(name), out_dir(name)
    was, now = read_info(final), read_info(work)
    if work == final or not was or not now:
        return []

    def rows(d):
        try:
            return {r["file"]: r for r in pd.read_csv(os.path.join(d, "summary.csv")).replace({np.nan: None}).to_dict("records")}
        except (OSError, ValueError, KeyError):
            return {}

    def shown(r):
        return {c: [int(r[f"{k}_display_lo"]), int(r[f"{k}_display_hi"])] for c, k in (("FITC", "green"), ("TRITC", "red"))
                if r.get(f"{k}_count") is not None and r.get(f"{k}_display_lo") is not None}

    def num(v):
        return round(float(v), 4) if isinstance(v, (int, float)) and not isinstance(v, bool) else v

    out = []
    a, b = rows(final), rows(work)
    for f in sorted(set(a) | set(b), key=core.natural_key):
        x, y = a.get(f), b.get(f)
        if not x or not y:
            out.append(dict(file=f, stack=False, change="removed" if x else "added", display=None, use=None, numbers=[],
                            turned=None, colonies=None, undo=False))
            continue
        d = dict(file=f, stack=False, change="changed", display=None, use=None, numbers=[], colonies=None,
                 turned=[num(r.get("rotation_ccw_deg")) for r in (x, y)] if any(num(x.get(k)) != num(y.get(k)) for k in ("rotation_ccw_deg", "cut")) else None)
        if shown(x) != shown(y):
            d["display"] = [shown(x), shown(y)]
        if str(x.get("use")) != str(y.get("use")) or str(x.get("retake_of")) != str(y.get("retake_of")):
            d["use"] = [dict(use=str(r.get("use")) == "True", retake_of=r.get("retake_of")) for r in (x, y)]
        d["numbers"] = [[k, num(x.get(k)), num(y.get(k))] for k in NUMBERS if num(x.get(k)) != num(y.get(k))]
        if d["display"] or d["use"] or d["numbers"] or d["turned"]:
            d["undo"] = bool(d["display"]) and not d["use"] and not d["turned"]
            out.append(d)
    za = {z["file"]: z for z in was.get("zstacks") or [] if z.get("file")}
    zb = {z["file"]: z for z in now.get("zstacks") or [] if z.get("file")}
    for f in sorted(set(za) | set(zb), key=core.natural_key):
        x, y = za.get(f), zb.get(f)
        if not x or not y:
            out.append(dict(file=f, stack=True, change="removed" if x else "added", display=None, use=None, numbers=[],
                            turned=None, colonies=None, undo=False))
            continue
        cols = [(z.get("colonies") or {}).get("n") for z in (x, y)]
        same_cols = [{k: v for k, v in (z.get("colonies") or {}).items() if k != "made"} for z in (x, y)]
        d = dict(file=f, stack=True, change="changed", use=None, numbers=[],
                 display=[x.get("display"), y.get("display")] if x.get("display") != y.get("display") else None,
                 turned=[x.get("rotation_ccw_deg"), y.get("rotation_ccw_deg")] if x.get("rotation_ccw_deg") != y.get("rotation_ccw_deg") else None,
                 colonies=cols if same_cols[0] != same_cols[1] else None)
        if d["display"] or d["turned"] or d["colonies"]:
            d["undo"] = bool(d["display"]) and not d["turned"] and not d["colonies"] and not x.get("error") and not y.get("error")
            out.append(d)
    return out


def folder_row(name, path):
    ori, warnings, n = layout(path, name)
    S = exp_settings()
    status, info = pipeline.folder_status(path, review_dir(name), with_layout(S)) if config["output"] else ("new", None)
    who = parse_name(name)
    used = [k for k, o in ori.items() if o["use"]]
    row = dict(name=name, path=path, **who, group=survey.group_label(who), n=n, used=len(used),
               cuts=len({o["cut"] for o in ori.values() if not o.get("alone")}), retakes=sum(1 for o in ori.values() if o["retake_of"]),
               layout_warnings=[w for w in warnings if not w.startswith("retakes at one spot")],
               retake_notes=[w for w in warnings if w.startswith("retakes at one spot")], status=status, qc=0, green=None, red=None, stained=None,
               saved=saved_state(name, path, S, status, info) if config["output"] else "none",
               adjusted=len((info or {}).get("adjusted") or {}),
               why=pipeline.what_changed(path, info, with_layout(S), review_dir(name)) if status == "outdated" else [],
               counted=pipeline.counted_by(info["settings"], "TRITC" in info.get("channels", ["TRITC"])) if info else None)
    marks = load_checks().get(name, {}) if config["output"] else {}
    row["checks"] = {k: check_ok(k, marks.get(k), path, info) for k in ("positions", "images")}
    row["checked_at"] = {k: marks.get(k + "_at") if row["checks"][k] else None for k in ("positions", "images")}
    # the plots can use what was saved, also when there are changes since
    row["plots"] = row["saved"] == "saved" or row["saved"] == "unsaved" and \
        pipeline.folder_status(path, out_dir(name), with_layout(S))[0] == "done"
    row["changed"] = unsaved_changes(name, info or {}) if row["saved"] == "unsaved" else []
    row["saved_at"] = (read_info(out_dir(name)) or {}).get("saved") if row["saved"] != "none" else None
    seen = marks.get("seen") or {}
    # captures opened on step 3; they belong to one processing run and clear when it's processed again
    row["seen"] = seen.get("files", []) if info and seen.get("token") == check_token("images", path, info) else []
    row["recheck"] = 0 if row["checks"]["images"] else len(marks.get("recheck") or [])      # images that changed since it was checked
    row["to_see"] = used + [z["file"] for z in (info or {}).get("zstacks") or [] if z.get("file") and not z.get("error")]
    row["stacks_missing"] = zstack.missing(zstack.find(path, left_out(path)), info) if status == "done" and path else []
    row["edges"] = [(z.get("colonies") or {}).get("edge") for z in (info or {}).get("zstacks") or [] if not z.get("error")]
    if info:
        sp = os.path.join(review_dir(name), "summary.csv")
        if os.path.exists(sp):
            s = pd.read_csv(sp)
            u = s[s["use"]]
            avg = lambda k: round(float(u[k].mean()), 2) if k in u and u[k].notna().any() else None
            row.update(green=round(float(u["green_count"].mean()), 1), red=avg("red_count"), stained=avg("stained_density_pct"),
                       qc=int(s["qc_flags"].notna().sum()), finished=info.get("finished"),
                       version=pipeline.work_token(info))
    return row


def stack_source(path, entry):
    """The scan file of a z-stack sum, or None if it isn't there or is another one now."""
    if not path or entry.get("error"):
        return None
    src = os.path.join(path, os.path.basename(entry["source"][0]))
    return src if os.path.isfile(src) and zstack.signature(src) == list(entry["source"]) else None


def slice_picture(name, q):
    """One slice of a z-stack, read from the scan: (jpeg, problem)."""
    path = scan_folders().get(name)
    e = next((z for z in (read_info(review_dir(name)) or {}).get("zstacks") or [] if z["file"] == q.get("file")), None) if path else None
    src = e and stack_source(path, e)
    if not src:
        return None, "This z-stack isn't among the scans."
    try:
        i = int(q["z"])
        ranges = {c: [int(v) for v in q[c].split(",")] for c in e["channels"] if c in zstack.DISPLAY or c == "TD" and c in q}
    except (KeyError, ValueError):
        return None, "Each channel needs a range."
    if not 0 <= i < e["slices"] or not all(len(r) == 2 and r[0] < r[1] for r in ranges.values()):
        return None, "There is no such slice."
    return zstack.slice_image(src, i, e["rotation_ccw_deg"], ranges, q.get("over") == "1"), None


def folder_detail(name, path):
    ori, warnings, n = layout(path, name)
    caps = []
    for f, o in ori.items():
        caps.append(dict(file=f, cut=o["cut"], rot=o["rot"], angle=round(o["angle"], 1), dx=round(o["dx"]),
                         dy=round(o["dy"]), use=o["use"], retake_of=o["retake_of"], flags=o["flags"], by_hand=o.get("by_hand", ""), alone=o.get("alone", False)))
    caps.sort(key=lambda c: core.natural_key(c["file"]))
    known = survey.files(path) if path else {}
    for c in caps:      # a scan without brightfield has no such picture
        c["td"] = "TD" in (known.get(c["file"]) or {}).get("channels", ["TD"])
        c["away"] = bool(path) and survey.is_offloaded(os.path.join(path, c["file"] + ".nd2"))
    d = folder_row(name, path)
    d.update(captures=caps, left_out=sorted((f for f in left_out(path) if f in survey.files(path) and
                                             survey.read(os.path.join(path, f + ".nd2"))["kind"] == "image"), key=core.natural_key) if path else [])
    rd = review_dir(name)
    sp = os.path.join(rd, "summary.csv")
    d["zstacks"] = (read_info(rd) or {}).get("zstacks") or [] if d["status"] != "new" else []
    for z in d["zstacks"]:          # can its slices be shown? Only from the file the sum was made of
        src = stack_source(path, z)
        z["away"] = bool(src) and survey.is_offloaded(src)
        src = None if z["away"] else src
        m = src and survey.read(src)
        z["colonies_file"] = os.path.isfile(os.path.join(rd, "colonies", z["file"] + ".json"))
        z["depth_factor"] = zstack.depth_factor(m.get("na"), m.get("immersion")) if m else None
    d["rel"] = os.path.relpath(rd, config["output"]) if config["output"] else name
    d["differences"] = differences(name) if config["output"] and d["saved"] == "unsaved" else []
    d["overviews"] = [o for o in overviews.find(path, left_out(path)) if not survey.is_offloaded(os.path.join(path, o["file"] + ".nd2"))] \
        if path and layout_kind() == "spots" else []
    if d["status"] != "new" and os.path.exists(sp):
        s = pd.read_csv(sp).replace({np.nan: None})
        d["summary"] = s.to_dict("records")
        d["warnings_all"] = [w for w in open(os.path.join(rd, "warnings.txt"), encoding="utf-8", errors="replace").read().splitlines() if w]
        d["run_info"] = read_info(rd)
        # what the results folder holds: the saved files, also while there are changes not saved yet (the working copy
        # is the app's own, never shown); a folder never saved has only the working copy, listed without links
        saved = os.path.isfile(os.path.join(out_dir(name), "run_info.json"))
        d["files_saved"] = saved
        d["files_old_names"] = core.file_names(out_dir(name) if saved else rd) < core.FILE_NAMES     # saved before 1.6
        d["files"] = sorted(f.replace(os.sep, "/") for f in pipeline.files_in(out_dir(name) if saved else rd))
    return d


def preview(path, file, kind, rot=None):
    """Oriented thumbnail made straight from the raw file (for folders not processed yet). rot: as the page
    shows it already, when it was just turned by hand."""
    if rot not in (0, 90, 180, 270):
        ori = layout(path)[0]
        rot = ori[file]["rot"] if file in ori else 0      # left out: as it was scanned
    S = exp_settings()
    key = (path, file, kind, json.dumps(S["display"]))     # kept as scanned, so turning it needs no reading
    if key not in preview_cache:
        ch = core.load(os.path.join(path, file + ".nd2"))[0]
        if kind == "td" and "TD" in ch:
            arr = core.td8(ch["TD"])
        else:
            black = np.zeros(next(iter(ch.values())).shape, np.uint8)
            arr = core.composite(*(core.display8(ch[c], c, S["display"]) if c in ch else black for c in ("FITC", "TRITC")))
        im = Image.fromarray(arr)
        im.thumbnail((pipeline.THUMB, pipeline.THUMB))
        preview_cache[key] = im.convert("RGB")
    b = io.BytesIO()
    Image.fromarray(np.rot90(np.asarray(preview_cache[key]), rot // 90)).save(b, "JPEG", quality=85)
    return b.getvalue()


def map_picture(path, file, kind):
    """The overview of a folder as a picture ('plain', or 'color' with the stains over it). Both are kept
    beside the working copies, so the large scan is read only once."""
    src = os.path.join(path, file + ".nd2")
    if file not in survey.files(path) or survey.read(src)["kind"] != "large":
        return None
    st = os.stat(src)
    colors = ("FITC", "TRITC") if has_red() else ("FITC",)
    key = _hash([overviews.VERSION, os.path.basename(path.rstrip("/")), file, st.st_size, st.st_mtime_ns, colors])
    home = os.path.join(config["output"] or "", WORK)
    kept = lambda k: os.path.join(home, ".overviews", f"{key}_{k}.jpg")
    with map_lock:
        if key not in map_cache:
            pics = {}
            if config["output"]:
                for k in ("plain", "color"):
                    if os.path.isfile(kept(k)):
                        pics[k] = open(kept(k), "rb").read()
            if not pics:
                pics = overviews.pictures(src, colors)
                if config["output"] and os.path.isdir(home):      # nothing is put in a results folder that isn't used yet
                    try:
                        os.makedirs(os.path.dirname(kept("plain")), exist_ok=True)
                        for k, b in pics.items():
                            with open(kept(k) + ".part", "wb") as f:
                                f.write(b)
                        for k in pics:
                            os.replace(kept(k) + ".part", kept(k))
                    except OSError:
                        pass        # only slower the next time
            while len(map_cache) >= 40:
                map_cache.pop(next(iter(map_cache)))
            map_cache[key] = pics
        return map_cache[key].get(kind)


# ---------- processing job

ROOM = 2.0      # what a processed folder takes on the disk, at most, as a multiple of its scans


class ResultsProblem(Exception):
    """Nothing can be written to the results folder."""

    def __str__(self):
        return str(self.args[0])


class _AwakeOnWindows:
    """Windows keeps awake while a thread that asked for it is alive: one thread asks, then waits for terminate()."""
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001

    def __init__(self):
        self.done = threading.Event()
        self.thread = threading.Thread(target=self._hold, daemon=True)
        self.thread.start()

    def _hold(self):
        k = ctypes.windll.kernel32
        k.SetThreadExecutionState(self.ES_CONTINUOUS | self.ES_SYSTEM_REQUIRED)
        self.done.wait()
        k.SetThreadExecutionState(self.ES_CONTINUOUS)

    def terminate(self):
        self.done.set()

    def wait(self):
        self.thread.join(5)


def stay_awake():
    """Keeps the computer from falling asleep while it processes (not with the lid closed). Ends with the app at the latest."""
    if platform.system() == "Windows":
        try:
            return _AwakeOnWindows()
        except (OSError, AttributeError):
            return None
    if platform.system() != "Darwin":
        return None
    try:
        return subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])
    except OSError:
        return None


MAX_PATH = 260         # Windows' limit on a path, unless long paths are turned on
LONGEST_END = "_composite_brightfield.png"


def long_paths_on():
    """Are paths longer than 260 characters allowed? Always off Windows; on Windows only with LongPathsEnabled."""
    if platform.system() != "Windows":
        return True
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\FileSystem") as k:
            return winreg.QueryValueEx(k, "LongPathsEnabled")[0] == 1
    except OSError:
        return False


TOO_LONG = ("Windows can't use paths this long (260 characters): {path}. Choose a results folder with a shorter path "
            "(for example C:\\Results), or shorten the folder and scan names.")


def fits_path(name, path):
    """Stop before a folder whose longest result file would pass Windows' path limit, instead of in the middle."""
    if long_paths_on():
        return
    longest = max((os.path.splitext(os.path.basename(p))[0] for p in core.matching(path, core.ND2)), key=len, default="")
    f = os.path.join(config["output"], WORK, "." + name + ".saving", "raw_oriented", longest + LONGEST_END)
    if len(f) >= MAX_PATH:
        raise ValueError(TOO_LONG.format(path=f))       # this folder only: the others may fit


def room_for(path, only=False):
    """Stop before a folder that doesn't fit, instead of in the middle of it."""
    need = 100e6 if only else 100e6 + ROOM * sum(os.path.getsize(p) for p in core.find_captures(path, left_out(path)))
    free = shutil.disk_usage(config["output"]).free
    if free < need:
        raise ResultsProblem(f"The disk with the results is almost full: {free / 1e9:.1f} GB free, and the next folder needs about {need / 1e9:.1f} GB. "
                             "Free some space, then process again.")


def run_job():
    awake = stay_awake()
    try:
        _run_job()
    except Exception as e:      # before or between the folders: for example the settings can't be read
        traceback.print_exc()
        report.note_error()
        with lock:
            job.update(running=False, current=None, message="", queue=[], problem=plain(e))
            stacks_only.clear()
            colony_jobs.clear()
    finally:
        if awake:
            awake.terminate()
            awake.wait()


def _run_job():
    S = with_layout(exp_settings())
    ij = None
    while True:
        with lock:
            if not job["queue"]:
                job.update(running=False, current=None, message="")
                break
            name = job["queue"].pop(0)
            job.update(current=name, step=0, steps=0, message="starting")
        path = scan_folders().get(name)
        try:
            if results_gone():
                raise ResultsProblem(GONE)
            try:
                os.makedirs(os.path.join(config["output"], WORK), exist_ok=True)
                if not os.access(os.path.join(config["output"], WORK), os.W_OK):
                    raise PermissionError(errno.EACCES, "", config["output"])
            except OSError as e:
                raise ResultsProblem(plain(e))
            if path is None:
                raise ValueError("folder not found in the input folder")
            if S["engine"] == "imagej" and ij is None:
                with lock:
                    job["message"] = "starting Fiji (first time takes a minute)"
                from cellpipe import particles_ij as ij
                ij.start()

            def progress(d, t, m):
                with lock:
                    job.update(step=d, steps=t, message=m)
            with lock:
                only = name in stacks_only
                stacks_only.discard(name)
                edges = colony_jobs.pop(name, None)
            bring(name, path, progress)
            fits_path(name, path)
            room_for(path, only or bool(edges))
            if edges:
                with adjust_lock:
                    w = ensure_work(name)
                done = colonies.add_to_folder(path, w, edges, lambda n, d, t: progress(
                    d, t, f"finding colonies in {n}, slice {d} of {t}"))
                with adjust_lock:
                    adj = load_adjustments()
                    adj.setdefault(name, {}).update({colonies.KEY + f: {"edge": e} for f, e in done.items()})
                    save_adjustments(adj)
                with lock:
                    job["done"].append(name)
                    job["errors"].pop(name, None)
                continue
            if only:
                with adjust_lock:
                    w = ensure_work(name)
                zstack.add_to_folder(path, w, load_adjustments().get(name, {}), lambda i, n, d, t: progress(
                    d, t, f"adding up {n}, slice {d} of {t}"), left_out(path), by_hand(name))
                with lock:
                    job["done"].append(name)
                    job["errors"].pop(name, None)
                continue
            # a fresh working copy: its TIFFs may be hard-linked into the saved folder, so they are
            # never rewritten in place
            before, was = what_was_checked(review_dir(name)), (read_info(review_dir(name)) or {}).get("finished")
            shutil.rmtree(work_dir(name), ignore_errors=True)
            pipeline.process_folder(path, work_dir(name), S, progress, ij, load_adjustments().get(name, {}), name)
            keep_checks(name, before, was, (read_info(work_dir(name)) or {}).get("finished"))
            with lock:
                job["done"].append(name)
                job["errors"].pop(name, None)
        except Exception as e:
            traceback.print_exc()
            report.note_error()
            with lock:      # what is wrong with the results folder or the drive would stop every folder: say it once
                if isinstance(e, ResultsProblem) or isinstance(e, OSError) and (
                        e.errno in (errno.ENOSPC, errno.EROFS) or not os.path.isdir(config["input"]) or results_gone()):
                    job.update(problem=plain(e), queue=[])
                    stacks_only.clear()
                    colony_jobs.clear()
                else:
                    job["errors"][name] = plain(e)


def engine(S):
    """Fiji, started once, when the experiment uses it."""
    global ij_engine
    if S["engine"] != "imagej":
        return None
    if ij_engine is None:
        from cellpipe import particles_ij
        particles_ij.start()
        ij_engine = particles_ij
    return ij_engine


def move_old_thumbs():
    """Results from before 1.6: their small copies in images/thumbs/ go to the cache, once per results folder, in the
    background (cellpipe/old_thumbs.py; to be removed in a later release). Done folders cost one look at a list."""
    out = config["output"]
    if out and not old_thumbs.is_done(out):
        threading.Thread(target=old_thumbs.migrate_old_thumbs, args=(out, adjust_lock), daemon=True).start()


def ensure_work(name):
    """A working copy to adjust. Saving removes it, so a saved folder gets a new one from its results."""
    w = work_dir(name)
    if not os.path.exists(os.path.join(w, "run_info.json")):
        src = out_dir(name)
        if not os.path.exists(os.path.join(src, "run_info.json")):
            raise ValueError("Process this folder first.")
        shutil.rmtree(w, ignore_errors=True)
        os.makedirs(os.path.dirname(w), exist_ok=True)
        pipeline.copy_results(src, w)
    pipeline.rename_old(w)      # a working copy from before 1.6: what is written now has the names of now
    return w


def to_reveal(b):
    """What /api/reveal shows: (path, None) or (None, why not). path: relative to the results folder, a file by its name
    now (in results from before 1.6, the file of its name then), or with exact the file of that very name."""
    if b.get("launcher"):   # the app in Applications that starts this copy
        app = launcher.shown(HERE)
        return (app["path"], None) if app else (None, "The app isn't in the Start menu." if platform.system() == "Windows" else "The app isn't in Applications.")
    if b.get("past"):       # a scans or results folder from the list of past scans, and nothing else
        f = b["past"]
        if f not in {x for r in config["recent"] + [config] for x in (r["input"], r["output"]) if x} or not os.path.isdir(f):
            return None, "That folder is not there any more."
        return f, None
    f = os.path.normpath(os.path.join(config["output"], b.get("path", "")))
    if not b.get("exact"):
        f = core.result_file(f)
    if not config["output"] or not inside(f, config["output"]) or not os.path.exists(f):
        return None, "not found"
    return f, None


def show_in_finder(f):
    """A file selected in its folder, or a folder opened (Finder, Explorer, or the file manager)."""
    if platform.system() == "Darwin":
        subprocess.run(["open", "-R", f] if os.path.isfile(f) or f.endswith(".app") else ["open", f])   # "open" would start an app
    elif platform.system() == "Windows":
        if os.path.isfile(f):       # selected in its folder; os.startfile would open it in Excel or a viewer
            subprocess.Popen(f'explorer /select,"{os.path.normpath(f)}"')   # one string: explorer reads its own quotes
        else:
            os.startfile(f)
    else:
        subprocess.run(["xdg-open", f])


# ---------- folder picking

# The system's folder window takes most of a second to create, so one is made in advance (when the
# page is about to need it) and waits on its input for the question to ask.
PICKER = """ObjC.import('Cocoa');
const app = $.NSApplication.sharedApplication; app.setActivationPolicy(1);
const p = $.NSOpenPanel.openPanel; p.canChooseDirectories = true; p.canChooseFiles = false; p.canCreateDirectories = true;
const d = $.NSFileHandle.fileHandleWithStandardInput.availableData;
if (d.length > 0) {
  const q = JSON.parse($.NSString.alloc.initWithDataEncoding(d, $.NSUTF8StringEncoding).js);
  p.message = q.prompt; p.prompt = 'Choose';
  if (q.start) p.directoryURL = $.NSURL.fileURLWithPath(q.start);
  app.activateIgnoringOtherApps(true);
  p.runModal == 1 ? p.URL.path.js : '';
} else '';"""
picker = None
picker_lock = threading.Lock()


def warm_picker():
    global picker
    with picker_lock:
        if platform.system() == "Darwin" and (picker is None or picker.poll() is not None):
            picker = subprocess.Popen(["osascript", "-l", "JavaScript", "-e", PICKER], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, text=True)


def pick_folder(prompt, start=""):
    """The chosen folder, "" if cancelled, None where there is no system folder window."""
    global picker
    if platform.system() != "Darwin":
        return None
    warm_picker()
    with picker_lock:
        p, picker = picker, None
    path, _ = p.communicate(json.dumps({"prompt": prompt, "start": start if os.path.isdir(start) else ""}))
    return path.strip().rstrip("/")


def _there(r):
    """Where a remembered experiment is now: ready, results (the scans aren't here), or why it can't be opened."""
    inp, out = r["input"], r["output"]
    drive = lambda p: (m := re.match(r"(/Volumes/[^/]+|/media/[^/]+/[^/]+|[A-Za-z]:|//[^/]+/[^/]+)", p.replace("\\", "/"))) and m[1]
    scans_, res = bool(inp) and os.path.isdir(inp), bool(out) and os.path.isdir(out)

    def missing(p):
        d = drive(p)
        return f"drive {d.split('/')[-1]} not connected" if d and not os.path.isdir(d + "/") else "not there"
    # each on its own, so it says both when both are missing
    where = dict(scans="" if scans_ or not inp else missing(inp),
                 results="" if res else "nothing saved" if not out or scans_ and not r.get("made") else missing(out))
    if scans_ and out and r.get("made") and not res:
        return dict(where, state="gone")
    if scans_ or res:
        saved = len(core.matching(out, "*", "run_info.json")) if res else 0
        waiting = len({os.path.basename(os.path.dirname(p)) for p in core.matching(os.path.join(out, WORK), "*", "run_info.json")}
                      - {os.path.basename(os.path.dirname(p)) for p in core.matching(out, "*", "run_info.json")}) if res else 0
        return dict(where, state="ready" if scans_ else "results", saved=saved,
                    unsaved=waiting, chosen=res and os.path.isfile(os.path.join(out, EXP_SETTINGS)))
    return dict(where, state="away")


def looks_offloaded(folder):
    """Are these scans offloaded? Only the first one that is found is asked, so it is quick."""
    todo = [folder]
    for d in todo:
        if len(todo) > 40 or folder.startswith("/Volumes/"):
            break
        if survey.is_offloaded(d):
            return True
        with os.scandir(d) as it:
            inside_ = sorted((e for e in it if not e.name.startswith(".")), key=lambda e: e.name)
        scan = next((e.path for e in inside_ if e.name.lower().endswith(".nd2")), None)
        if scan:
            return survey.is_offloaded(scan)
        todo += [e.path for e in inside_ if e.is_dir()]
    return False


def _nothing_in(r):
    """Nothing was ever made in this results folder: it isn't there and never was, or it only has the note of which
    scans it belongs to, and settings that are the standard ones or also in a later results folder of these scans."""
    out = r["output"]
    if not out or not os.path.isdir(out):
        return dict(empty=not r.get("made") or bool(r.get("blank")))       # not there now: as it was when last seen
    if any(not n.startswith("._") and n not in (SOURCE, EXP_SETTINGS, ".DS_Store") for n in os.listdir(out)):
        return dict(empty=False)

    def chosen(folder):
        try:
            return pipeline.settings_with_defaults(json.load(open(os.path.join(folder, EXP_SETTINGS))))
        except (OSError, ValueError, TypeError):
            return None
    mine = chosen(out)
    if mine is None:        # none, or they can't be read: then don't say there is nothing
        return dict(empty=not os.path.exists(os.path.join(out, EXP_SETTINGS)))
    return dict(empty=mine == pipeline.settings_with_defaults({}) or any(mine == chosen(p) for p in r["later"] if p))


def _look_up(rows, ask, where):
    """Add ask(row) to each row. Folders are looked up per drive at the same time, for 2 seconds at most:
    a network drive that is away can take minutes."""
    by = {}
    for r in rows:
        by.setdefault("/".join(where(r).split("/")[:3]), []).append(r)

    def look(rs):
        for r in rs:
            try:
                r.update(ask(r))
            except OSError:
                pass
    threads = [threading.Thread(target=look, args=(rs,), daemon=True) for rs in by.values()]
    for t in threads:
        t.start()
    end = time.monotonic() + 2
    for t in threads:
        t.join(max(0, end - time.monotonic()))


def recent_experiments(limit=0, history=False):
    """The other experiments used here, newest first, and where they are now. One scan folder has several lines
    only if there is something in each of the results folders: trying out results folders leaves no empty lines.
    history: all of them, with the one that is open first."""
    now, later, others, again = (config["input"], config["output"]), {config["input"]: [config["output"]]}, [], []
    for r in config["recent"]:
        if (r["input"], r["output"]) == now:
            continue
        x = dict(r)
        if x["input"] and x["input"] in later:
            again.append(x)
            x["later"] = list(later[x["input"]])
        later.setdefault(x["input"], []).append(x["output"])
        others.append(x)
    _look_up(again, _nothing_in, lambda r: r["output"])
    with lock:      # remembered for when its drive isn't connected
        news = [(known(r["input"], r["output"]), r["empty"]) for r in again if "empty" in r]
        news = [(r, e) for r, e in news if r and bool(r.get("blank")) != e]
        for r, e in news:
            r["blank"] = e
        if news:
            save_config()
    others = [{k: v for k, v in r.items() if k not in ("empty", "later", "blank")} for r in others if not r.get("removed") and not r.get("empty")]
    open_ = [dict(known(*now) or dict(input=now[0], output=now[1]), open=True)] if history and any(now) else []
    out = [dict(r, state="away", scans="no answer from the drive", results="no answer from the drive") for r in open_ + others[:limit or None]]
    _look_up(out, _there, lambda r: r["input"] or r["output"])
    _look_up([r for r in out if r["state"] == "ready"], lambda r: dict(offloaded=looks_offloaded(r["input"])), lambda r: r["input"])
    return dict(total=len(others), list=[dict(r, connected=r["state"] != "away") for r in out])


def list_dirs(path):
    path = os.path.expanduser(path or "~")
    if not os.path.isdir(path):
        path = os.path.dirname(path)
    try:
        subs = sorted(d for d in os.listdir(path) if not d.startswith(".") and os.path.isdir(os.path.join(path, d)))
    except OSError:
        subs = []
    roots = ["/Volumes/" + v for v in sorted(os.listdir("/Volumes"))] if os.path.isdir("/Volumes") else []
    if hasattr(os, "listdrives"):       # Windows
        roots = os.listdrives()
    return dict(path=path, parent=os.path.dirname(path), dirs=subs, roots=[os.path.expanduser("~")] + roots,
                nd2=len(core.find_captures(path)))


# ---------- HTTP


def clean(o):
    """NaN and infinity become null: JSON has no NaN, and a browser can't read a reply that has one."""
    if isinstance(o, float):
        return o if o == o and o not in (float("inf"), float("-inf")) else None
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.generic):
        return clean(o.item())
    return o

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json", cache=False):
        if not isinstance(body, (bytes, bytearray)):
            body = json.dumps(clean(body), default=str, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "max-age=3600" if cache else "no-store")
        self.end_headers()
        self.wfile.write(body)

    def fail(self, code, msg):
        self.send(code, {"error": msg})

    def json_sent(self):
        """True if the request says it is JSON. A page on another site can send text/plain (also with
        ";x=application/json" after it) without asking first, but application/json itself only after a preflight
        (OPTIONS), which this app doesn't answer. So only the type itself counts, not the words anywhere in the header."""
        return (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() == "application/json"

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def one_scan(self, b):
        """{folder, file, turn: degrees, use: true} or {undo: true}. Kept with the experiment's settings, for
        this file only, and used each time the folder is processed."""
        if not config["output"]:
            return self.fail(400, "Choose a results folder first. These choices are kept with the results.")
        name, file = b.get("folder"), str(b.get("file") or "")
        path = scans().get(name)
        stack = file.startswith("SUM_")
        src = os.path.join(path or "", (file[4:] if stack else file) + ".nd2")
        if not path or os.path.basename(src) not in os.listdir(path):
            return self.fail(404, "This scan isn't there.")
        if "turn" in b and b["turn"] not in (0, 90, 180, 270):
            return self.fail(400, "Turn by 0, 90, 180 or 270 degrees.")
        with lock:
            if job["running"]:
                return self.fail(409, "Wait until processing has finished.")
            S = exp_settings()
            mine = S["scans"].setdefault(name, {})
            key = file[4:] if stack else file
            old = mine.get(key) if key in mine and pipeline.same_scan(mine[key], src) else {}
            new = {} if b.get("undo") else {**(old or {}), **{k: b[k] for k in ("turn", "use") if k in b}, "size": os.path.getsize(src), "taken": pipeline.taken(src)}
            mine.pop(key, None)
            if set(new) - {"size", "taken"}:
                mine[key] = new
            if not mine:
                del S["scans"][name]
            save_exp_settings(S)
        if stack and read_info(review_dir(name)):
            with adjust_lock:
                w = ensure_work(name)
                info = read_info(w)
                rot = new.get("turn")
                if rot is None:     # back to what the rule says
                    m = survey.read(src)
                    rot = core.side_of(m["x"], m["y"], pipeline.capture_positions(path, left_out(path)), layout(path, name)[0])[0]
                e = zstack.turn_by_hand(w, file, rot, bool(new))
        return self.send(200, dict(folder=folder_detail(name, path), settings=exp_settings()))

    def elsewhere(self):
        """True (and answered) if the page asking still shows another experiment than the one open now."""
        mine = self.headers.get("X-Experiment")
        if not mine or mine == experiment():
            return False
        self.send(409, {"error": "Another experiment was opened in another window.", "moved": True})
        return True

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        p = unquote(u.path)
        if self.elsewhere():
            return
        now = opened[0]
        survey.only_while(lambda: opened[0] == now)
        survey.downloads(False)
        try:
            if p == "/" or p.startswith("/web/"):
                f = os.path.join(WEB, "index.html" if p == "/" else p[5:])
                if not inside(f, WEB) or not os.path.isfile(f):
                    return self.fail(404, "not found")
                return self.send(200, open(f, "rb").read(), mimetypes.guess_type(f)[0] or "text/plain")
            if p == "/api/update":
                return self.send(200, updates.status(now=q.get("now") == "1"))
            if p == "/api/state":
                if q.get("fresh"):      # the page reads everything again
                    _recent.clear()
                    survey.doing()
                with lock:
                    j = dict(job)
                return self.send(200, dict(config=config, settings=shown_settings(), defaults=pipeline.DEFAULTS,
                                           results_only=results_only(), layout=layout_kind(), red=has_red(), colony_edge=colonies.EDGE,
                                           output_missing=results_gone(), experiment=experiment(),
                                           input_missing=bool(config["input"]) and not os.path.isdir(config["input"]),
                                           **about_scans(),
                                           figure=load_figure() if config["output"] else {},
                                           results_home=RESULTS_HOME,
                                           java=java_available(), job=j, platform=platform.system(), launcher=launcher.shown(HERE)))
            if p == "/api/recent":
                return self.send(200, recent_experiments(0, history=True) if q.get("all") else recent_experiments(4))
            if p == "/api/far":         # asked while an experiment is being opened: how many scans are read
                return self.send(200, dict(survey.far, name=os.path.basename(config["input"] or config["output"] or "")))
            if p == "/api/who":
                return self.send(200, who())
            if p == "/api/here":        # asked every few seconds by an open page: is everything still as it shows?
                return self.send(200, dict(experiment=experiment(), running=job["running"], results=os.path.isdir(config["output"]),
                                           scans=os.path.isdir(config["input"]), gone=results_gone(), files=files_now()))
            if p == "/api/overview":
                survey.doing("compare")
                return self.send(200, {"overview": overview()})
            if p == "/api/range":
                try:
                    return self.send(200, brightness_range(q))
                except ValueError as e:
                    return self.fail(400, str(e))
            if p == "/api/suggest":     # suggestions for more captures: the counts of each choice, and the job
                if q.get("folder"):
                    return self.send(200, more_scopes(q["folder"]))
                with lock:
                    now = copy.deepcopy(more)
                return self.send(200, now)
            if p == "/api/learn":       # Settings: what was learned; with folder and file: the suggestion for that image
                if q.get("folder"):
                    return self.send(200, learn_suggest(q["folder"], q.get("file", "")))
                return self.send(200, learn_status())
            if p == "/api/range/progress":
                return self.send(200, reading)
            if p == "/api/range/image":
                if (q.get("folder"), q.get("file")) not in green_files():
                    return self.fail(404, "not found")
                return self.send(200, range_example(q), "image/png", cache=True)
            if p == "/api/folders":
                if results_gone():
                    return self.send(200, [])
                rows, all_ = [], scan_folders()
                for i, (n, path) in enumerate(all_.items()):
                    survey.check()
                    survey.doing("check", i, len(all_))
                    rows.append(folder_row(n, path))
                now = dict(saved=sum(r["saved"] != "none" for r in rows), total=len(rows))
                with lock:
                    e = known(config["input"], config["output"])
                    if rows and e and any(e.get(k) != v for k, v in now.items()):
                        e.update(now)
                        save_config()
                return self.send(200, rows)
            if p.startswith("/api/folder/"):
                name = p[len("/api/folder/"):]
                folders = scan_folders()
                if name not in folders:
                    return self.fail(404, "no such folder")
                return self.send(200, folder_detail(name, folders[name]))
            if p == "/api/preview":
                path = scan_folders().get(q.get("folder", ""))
                if not path:
                    return self.fail(404, "no such folder")
                return self.send(200, preview(path, q["file"], q.get("kind", "td"), int(q["r"]) if q.get("r", "").isdigit() else None), "image/jpeg", cache=True)
            if p == "/api/slice":
                pic, problem = slice_picture(q.get("folder", ""), q)
                return self.send(200, pic, "image/jpeg", cache=True) if pic else self.fail(404, problem)
            if p == "/api/map":
                path = scan_folders().get(q.get("folder", ""))
                pic = path and map_picture(path, q.get("file", ""), q.get("kind", "plain"))
                return self.send(200, pic, "image/jpeg", cache=True) if pic else self.fail(404, "no such overview")
            if p == "/api/plot":
                if not config["output"]:
                    return self.fail(400, "Choose a results folder first.")
                from cellpipe import plots
                opts = json.loads(q.get("p", "{}"))
                S = exp_settings()
                saved = [n for n, path in scan_folders().items()
                         if pipeline.folder_status(path, out_dir(n), with_layout(S))[0] == "done"]
                try:
                    svg, table, info = plots.render(config["output"], opts, saved, load_figure())
                except ValueError as e:
                    return self.fail(400, str(e))
                missing = [n for n in scan_folders() if n not in info["folders"] and n not in info["hidden"]]
                saved = plots.saved_state(config["output"], opts, load_figure(), table, info["drawing"])
                return self.send(200, dict(svg=svg, table=table.replace({np.nan: None}).to_dict("records"),
                                           stem=plots.file_stem(opts), missing=missing, saved_as=saved, **info))
            if p == "/api/methods":
                if not config["output"]:
                    return self.fail(400, "Choose a results folder first.")
                from cellpipe import methods
                S = exp_settings()
                names = [n for n, path in scan_folders().items()
                         if pipeline.folder_status(path, out_dir(n), with_layout(S))[0] == "done"]
                try:
                    return self.send(200, methods.write(config["output"], names))
                except ValueError as e:
                    return self.fail(400, str(e))
            if p == "/api/plots/saved":
                if not config["output"]:
                    return self.send(200, [])
                from cellpipe import plots
                return self.send(200, plots.saved_list(config["output"]))
            if p == "/api/dirs":
                return self.send(200, list_dirs(q.get("path")))
            if p == "/api/thumb":     # a small copy of a result picture, from the app's cache (made now if needed)
                name, file = q.get("folder", ""), q.get("file", "")
                if not config["output"] or name not in scan_folders() or not file:
                    return self.fail(404, "not found")
                base = out_dir(name) if q.get("saved") == "1" else review_dir(name)
                f = core.result_file(os.path.join(base, "images", file + ".png"))
                if not inside(f, os.path.join(base, "images")) or not os.path.isfile(f):
                    return self.fail(404, "not found")
                try:
                    return self.send(200, thumbs.get(config["output"], f), "image/jpeg", cache=True)
                except OSError:
                    return self.fail(404, "not found")
            if p.startswith("/saved/"):     # a file of the saved results, also while there are newer ones
                name, _, rest = p[7:].partition("/")
                base = out_dir(name) if config["output"] and name in scan_folders() else None
                f = core.result_file(os.path.join(base or "", rest))
                if not base or not inside(f, base) or not os.path.isfile(f):
                    return self.fail(404, "not found")
                return self.send(200, open(f, "rb").read(), mimetypes.guess_type(f)[0] or "application/octet-stream")
            if p.startswith("/rev/"):
                name, _, rest = p[5:].partition("/")
                base = review_dir(name) if config["output"] and name in scan_folders() else None
                f = core.result_file(os.path.join(base or "", rest))
                if not base or not inside(f, base):
                    return self.fail(404, "not found")
                if not os.path.isfile(f):
                    png = stack_channel(base, rest)
                    return self.send(200, png, "image/png") if png else self.fail(404, "not found")
                return self.send(200, open(f, "rb").read(), mimetypes.guess_type(f)[0] or "application/octet-stream")
            if p == "/api/counted":
                name, file = q.get("folder", ""), q.get("file", "")
                try:
                    if name not in scan_folders():
                        raise KeyError(name)
                    return self.send(200, counted_image(name, file), "image/png", cache=True)
                except (KeyError, OSError, ValueError):
                    return self.fail(404, "not found")
            if p == "/api/raw":
                # the turned 12-bit green and red channels of one capture, for previewing display ranges
                name, file = q.get("folder", ""), q.get("file", "")
                f = os.path.join(review_dir(name), "raw_oriented", file + ".tif") if name in scan_folders() else ""
                if not f or not inside(f, review_dir(name)) or not os.path.isfile(f):
                    return self.fail(404, "not found")
                import tifffile
                entry = next((z for z in (read_info(review_dir(name)) or {}).get("zstacks") or [] if z["file"] == file), None)
                if entry:   # a z-stack sum: 32-bit, the channels it has, and brightfield in standard greys
                    sums = zstack.load_sums(review_dir(name), entry)
                    if "TD" in sums:
                        sums["TD"] = zstack.grey(sums["TD"])
                    a = np.stack(list(sums.values())).astype("<f4")
                else:
                    a = tifffile.imread(f)          # green, red if there is one, brightfield
                    a = a[:2 if os.path.isfile(core.result_file(os.path.join(review_dir(name), "images", file + "_red.png"))) else 1].astype("<u2")
                body = np.ascontiguousarray(a).tobytes()
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("X-Shape", f"{a.shape[1]},{a.shape[2]}")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if p.startswith("/out/"):
                f = os.path.join(config["output"], p[5:])
                if not config["output"] or not inside(f, config["output"]) or not os.path.isfile(f):
                    return self.fail(404, "not found")
                return self.send(200, open(f, "rb").read(), mimetypes.guess_type(f)[0] or "application/octet-stream")
            return self.fail(404, "not found")
        except survey.Stopped:
            return self.send(409, {"error": "Other folders were opened.", "changed": True})
        except (BrokenPipeError, ConnectionResetError):
            return              # the page doesn't wait for this any more
        except Exception as e:
            traceback.print_exc()
            report.note_error()
            # changed: something was removed or replaced while it was read, so asking again can help
            return self.send(500, {"error": plain(e), "changed": isinstance(e, FileNotFoundError)})

    def do_POST(self):
        p = urlparse(self.path).path
        survey.only_while(lambda: True)
        survey.downloads(False)
        try:
            b = self.body()
            if self.elsewhere():
                return
            if results_gone() and p not in ("/api/config", "/api/update", "/api/recent", "/api/cancel", "/api/pick", "/api/quit"):
                return self.fail(409, GONE)
            if p == "/api/update":
                # JSON only: a page from another site can't send that to this app
                if not self.json_sent():
                    return self.fail(400, "not allowed")
                if updates.can_update():
                    return self.fail(400, updates.can_update())
                with lock:
                    if job["running"]:
                        return self.fail(409, "Wait until processing has finished, then update.")
                try:
                    v = updates.download()
                except ValueError as e:
                    return self.fail(502, str(e))
                with lock:
                    if job["running"]:
                        return self.fail(409, "Wait until processing has finished, then update.")
                    self.server.code = updates.RESTART
                threading.Timer(0.4, self.server.shutdown).start()   # start.py installs it and starts again
                return self.send(200, {"to": v})
            if p == "/api/quit":
                # JSON only, as for /api/update. While processing, only when the page asked first (force).
                if not self.json_sent():
                    return self.fail(400, "not allowed")
                with lock:
                    if job["running"] and not b.get("force"):
                        return self.send(409, {"error": "Processing is still running.", "running": True})
                    self.server.code = 0
                print("Stopped from the page (Quit).", flush=True)
                threading.Timer(0.3, self.server.shutdown).start()
                return self.send(200, {"ok": True})
            if p == "/api/config":
                asked[0] += 1
                mine = asked[0]
                survey.only_while(lambda: asked[0] == mine)
                survey.doing()
                inp = tidy(b.get("input", config["input"]))
                how, inside_of = "", ""
                was_open = any(r["input"] == inp and r.get("made") for r in config["recent"])
                if b.get("input") and os.path.isdir(inp) and not b.get("together") and not b.get("force") and not was_open:
                    found, other = pipeline.places(inp)     # scan folders further down: go there, or ask which
                    here = [p for p, _ in found if p == inp]
                    if len(found) == 1 and not here:
                        inside_of, inp = inp, found[0][0]
                    elif len(found) - len(here) > 1:
                        return self.send(409, {"error": f"{os.path.basename(inp)} has scans in several places. Choose one of them.",
                                               "places": [dict(path=p, name="" if p == inp else os.path.relpath(p, inp), folders=n) for p, n in found[:200]],
                                               "total": sum(n for _, n in found), "without": [os.path.relpath(p, inp) for p in other[:200]]})
                    elif not found and other:
                        return self.fail(400, f"{os.path.basename(inp)} has only z-stacks and overviews, no single images, so there is nothing to count.")
                settings = None
                if b.get("beside"):         # chosen on step 1: move from the folder it got to one next to the scans
                    out, how = free_results(inp), "beside"
                    old = os.path.join(config["output"], EXP_SETTINGS)
                    if same_folder(inp, config["input"]) and os.path.isfile(old) and not result_names():
                        settings = old
                elif b.get("output", "") is None:     # where it was last time, else a new one that is free
                    last = next((r["output"] for r in config["recent"] if r["input"] == inp and r["output"] and not r.get("removed")
                                 and (os.path.isdir(r["output"]) or not r.get("made"))), "")
                    out = last or free_results(inp)
                    how = "last" if last else "beside" if same_folder(os.path.dirname(out), os.path.dirname(inp)) else "new"
                else:
                    out = tidy(b.get("output", config["output"]))
                if inp and not os.path.isdir(inp) and not (out and has_results(out)):      # with results they can be looked at
                    return self.fail(400, f"Scan folder not found: {inp}")
                if inp and out and inside(out, inp):
                    return self.fail(400, "The output folder can't be inside the input folder. Choose a separate folder.")
                if inp and out and inside(inp, out):
                    return self.fail(400, "The input folder can't be inside the output folder.")
                if out and out != config["output"] and scans_in(out):
                    return self.fail(400, "There are scans in this folder, so it can't be used for results: saving could replace them. "
                                          f"Choose another folder. ({os.path.relpath(scans_in(out), out)})")
                owner = results_owner(out) if inp and out and os.path.isdir(out) else None
                if owner and not same_folder(owner, inp) and not moved_along(owner, inp, out) and not b.get("force"):
                    return self.send(409, {"error": f"This results folder has results from another scan folder: {owner}",
                                           "owner": owner, "free": free_results(inp)})
                if b.get("fresh"):      # the results folder is gone, and the person wants to start again there
                    try:
                        os.makedirs(out, exist_ok=True)
                    except OSError as e:
                        return self.fail(400, plain(e))
                with lock:
                    survey.check()
                    if job["running"]:
                        return self.fail(409, "Wait for processing to finish before changing folders.")
                    if (inp, out) != (config["input"], config["output"]):
                        opened[0] += 1
                        remember()
                        job.update(done=[], errors={}, problem="")      # those were about the other experiment
                    config.update(input=inp, output=out)
                    remember(opened=time.strftime("%Y-%m-%dT%H:%M:%S"), removed=False, blank=False)
                    save_config()
                    if settings and not os.path.exists(os.path.join(out, EXP_SETTINGS)):
                        os.makedirs(out, exist_ok=True)
                        shutil.copyfile(settings, os.path.join(out, EXP_SETTINGS))
                    if inp and out and os.path.isdir(out):
                        claim_results()
                move_old_thumbs()
                return self.send(200, dict(config, how=how, inside_of=inside_of, experiment=experiment()))
            if p == "/api/download":    # the offloaded scans
                with lock:
                    if job["running"]:
                        return self.fail(409, "Wait until processing has finished.")
                asked[0] += 1
                mine = asked[0]
                survey.only_while(lambda: asked[0] == mine)
                bad = download_scans()
                if bad:
                    return self.fail(502, f"{bad} scan{'s' if bad > 1 else ''} couldn't be downloaded. Check the internet connection, then try again.")
                return self.send(200, {"ok": True})
            if p == "/api/recent":      # take one off the list of past scans, or put it back. No files change
                with lock:
                    r = known(b.get("input"), b.get("output"))
                    if r:
                        r["removed"] = bool(b.get("removed"))
                        save_config()
                return self.send(200, recent_experiments())
            if p == "/api/settings":
                if not config["output"]:
                    return self.fail(400, "Choose an output folder first.")
                now = exp_settings()    # what was chosen on step 1 isn't on the settings page: keep it
                s = pipeline.settings_with_defaults({**now, **b, **{k: now[k] for k in pipeline.SETUP}})
                if s["engine"] == "imagej" and not java_available():
                    return self.fail(400, "Fiji needs Java 21 for Apple Silicon (brew install openjdk@21).")
                s["min_size"] = max(0, int(s["min_size"]))
                check_shares(s["count_from"])
                if s["threshold"] not in ("auto", "image", "fixed"):
                    return self.fail(400, "threshold must be auto, image or fixed")
                if s["display"]["FITC"] != now["display"]["FITC"]:      # changed here, not on step 1
                    s["range_set"] = s["display"]["FITC"] != pipeline.DEFAULTS["display"]["FITC"]
                for c, (lo, hi) in s["display"].items():
                    if not 0 <= lo < hi:
                        return self.fail(400, f"{c} display range must be low < high")
                save_exp_settings(s)
                return self.send(200, exp_settings())
            if p == "/api/setup":
                if not config["output"]:
                    return self.fail(400, "Choose a results folder first. These choices are kept with the results.")
                if results_only():
                    return self.fail(400, "Results only: this needs the scans.")
                with lock:
                    if job["running"] and set(b) - {"fine"}:
                        return self.fail(409, "Wait until processing has finished.")
                    try:
                        change_setup(b)
                    except (ValueError, AttributeError) as e:
                        return self.fail(400, str(e))
                return self.send(200, dict(overview=overview(), settings=exp_settings(), layout=layout_kind()))
            if p == "/api/scan":        # one scan turned or used by hand on step 2, or a z-stack turned on step 3
                return self.one_scan(b)
            if p == "/api/process":
                if not config["output"]:
                    return self.fail(400, "Choose an output folder first.")
                if results_only():
                    return self.fail(400, "The scans aren't here, so nothing can be processed. Connect them, or choose them on step 1.")
                with lock:
                    if more["running"]:
                        return self.fail(409, "Suggestions are being used for more captures. Wait for them to finish.")
                names = [n for n in b.get("folders", []) if n in scan_folders()]
                only = bool(b.get("stacks_only"))
                edges = None
                if "colonies" in b:     # {edge, file (else every stack of the folders)}
                    try:
                        edge = float((b["colonies"] or {}).get("edge") or colonies.EDGE)
                    except (AttributeError, TypeError, ValueError):
                        edge = 0
                    if not colonies.EDGES[0] <= edge <= colonies.EDGES[1]:
                        return self.fail(400, f"The edge has to be from {colonies.EDGES[0]:.0%} to {colonies.EDGES[1]:.0%}.")
                    S = exp_settings()
                    names = [n for n in names if pipeline.folder_status(scan_folders()[n], review_dir(n), with_layout(S))[0] == "done"]
                    edges = {n: {z["file"]: round(edge, 2) for z in (read_info(review_dir(n)) or {}).get("zstacks") or []
                                 if not z.get("error") and b["colonies"].get("file") in (None, z["file"])} for n in names}
                    names = [n for n in names if edges[n]]
                    if not names:
                        return self.fail(400, "There is no processed z-stack to look in.")
                if not has_red() and not exp_settings()["range_set"]:
                    return self.fail(400, "Choose the brightness range on step 1 first. It is used for every image.")
                if only:    # for folders processed already; the others get their z-stacks when processed
                    S = exp_settings()
                    names = [n for n in names if pipeline.folder_status(scan_folders()[n], review_dir(n), with_layout(S))[0] == "done"]
                claim_results()
                with lock:
                    free = [n for n in names if n not in job["queue"] and n != job["current"]]
                    if edges is not None:
                        colony_jobs.update({n: edges[n] for n in free})
                    elif only:
                        stacks_only.update(n for n in names if n not in job["queue"] and n != job["current"])
                    else:
                        stacks_only.difference_update(names)
                        for n in names:     # found again while processing, if they were before
                            if n in job["queue"]:
                                colony_jobs.pop(n, None)
                    new = free
                    job["queue"] += new
                    for n in new:
                        job["errors"].pop(n, None)
                    if job["running"]:
                        job["total"] += len(new)
                    elif job["queue"]:
                        job.update(running=True, done=[], started=time.time(), total=0, problem="")
                        job["total"] = len(new)
                        threading.Thread(target=run_job, daemon=True).start()
                return self.send(200, job)
            if p == "/api/seen":
                name, file = b.get("folder"), b.get("file")
                path = scan_folders().get(name)
                if not config["output"] or not path or not isinstance(file, str):
                    return self.fail(400, "bad capture")
                info = pipeline.folder_status(path, review_dir(name), with_layout(exp_settings()))[1]
                if not info:
                    return self.fail(400, "Process this folder first.")
                tok = check_token("images", path, info)
                with lock:
                    c = load_checks()
                    seen = c.setdefault(name, {}).get("seen") or {}
                    files = seen.get("files", []) if seen.get("token") == tok else []
                    if file not in files:
                        files.append(file)
                    c[name]["seen"] = {"token": tok, "files": files}
                    os.makedirs(config["output"], exist_ok=True)
                    write_json(os.path.join(config["output"], CHECKS), c)
                return self.send(200, {"seen": files})
            if p == "/api/suggest":     # use the suggestions for more captures: {scope: folder|unchecked|all, folder}
                if not self.json_sent():        # JSON only, as for /api/update: not from a page on another site
                    return self.fail(400, "not allowed")
                scope, name = b.get("scope"), b.get("folder")
                if scope not in ("folder", "unchecked", "all") or scope == "folder" and name not in scan_folders():
                    return self.fail(400, "bad scope")
                with lock:
                    if job["running"] or more["running"]:
                        return self.fail(409, "Wait for processing to finish." if job["running"] else "Suggestions are being used already.")
                    more.update(running=True, done=0, total=0, used=0, current="the suggestions", problem="", folders=[])
                try:
                    rows = [r for r in more_candidates([name] if scope == "folder" else None) if scope != "unchecked" or not r["checked"]]
                except Exception as e:
                    with lock:
                        more.update(running=False, current=None)
                    return self.fail(500, plain(e))
                with lock:
                    more["total"] = len(rows)
                threading.Thread(target=suggest_more, args=(rows,), daemon=True).start()
                with lock:
                    now = copy.deepcopy(more)
                return self.send(200, now)
            if p == "/api/learn":       # suggestions on or off, or forget everything learned
                if not self.json_sent():        # JSON only: forgetting can't be undone
                    return self.fail(400, "not allowed")
                if "on" in b:
                    learn.set_on(LEARNED, b["on"])
                if b.get("forget"):
                    learn.forget(LEARNED)
                return self.send(200, learn_status())
            if p == "/api/check":
                name, step = b.get("folder"), b.get("step")
                path = scan_folders().get(name)
                if not config["output"] or not path or step not in ("positions", "images"):
                    return self.fail(400, "bad check")
                info = pipeline.folder_status(path, review_dir(name), with_layout(exp_settings()))[1]
                if step != "positions" and not info:
                    return self.fail(400, "Process this folder first.")
                with lock:
                    c = load_checks()
                    on = b.get("on", True)
                    c.setdefault(name, {})[step] = check_token(step, path, info) if on else None
                    c[name][step + "_at"] = time.strftime("%Y-%m-%dT%H:%M:%S") if on else None
                    if step == "images":
                        c[name].pop("recheck", None)
                    os.makedirs(config["output"], exist_ok=True)
                    write_json(os.path.join(config["output"], CHECKS), c)
                if step == "images" and on:
                    learn_left(name)
                return self.send(200, folder_row(name, path))
            if p == "/api/adjust":
                name, file, ranges = b.get("folder"), b.get("file"), b.get("ranges")
                path = scan_folders().get(name)
                if not config["output"] or not path:
                    return self.fail(400, "bad folder")
                with lock:
                    if job["current"] == name or name in job["queue"]:
                        return self.fail(409, "This folder is being processed. Wait for it to finish.")
                S = exp_settings()
                if b.get("suggested"):      # a suggestion accepted: what it is comes from what the app guessed, not the page
                    try:
                        if b.get("all") or not take_suggestion(name, str(file or ""), file):
                            return self.fail(400, "There is no suggestion for this image any more.")
                    except ValueError as e:
                        return self.fail(400, str(e))
                    return self.send(200, folder_detail(name, path))
                undo = bool(b.get("unsuggest"))     # a suggestion taken, undone: back to the ranges before, as if never taken
                if undo and (b.get("all") or ((load_adjustments().get(name) or {}).get(str(file or "")) or {}).get("source") != "suggested"):
                    return self.fail(400, "This image has no suggestion to undo.")
                if ranges is not None:
                    try:
                        ranges = {c: [int(ranges[c][0]), int(ranges[c][1])] for c in (("FITC", "TRITC") if has_red() else ("FITC",))}
                    except (KeyError, TypeError, ValueError, IndexError):
                        return self.fail(400, "ranges must be {FITC: [lo, hi], TRITC: [lo, hi]}")
                    if not all(-65535 <= lo < hi <= 131071 for lo, hi in ranges.values()):
                        return self.fail(400, "Each range needs low < high.")
                    if ranges == {c: list(S["display"][c]) for c in ranges}:
                        ranges = None   # same as the experiment's: not an adjustment
                try:
                    adjust_images(name, [file] if not b.get("all") else None, ranges, file)
                except ValueError as e:
                    return self.fail(400, str(e))
                if undo:
                    learn_unaccept(name, file)
                elif isinstance(file, str):
                    learn_record(name, file, ranges, "hand")
                return self.send(200, folder_detail(name, path))
            if p == "/api/zstack":
                # brightness and contrast of one z-stack sum; ranges null = standard
                name, file, ranges = b.get("folder"), b.get("file"), b.get("ranges")
                path = scan_folders().get(name)
                if not config["output"] or not path:
                    return self.fail(400, "bad folder")
                with lock:
                    if job["current"] == name or name in job["queue"]:
                        return self.fail(409, "This folder is being processed. Wait for it to finish.")
                if ranges is not None:
                    try:
                        ranges = {c: [int(ranges[c][0]), int(ranges[c][1])] for c in zstack.ORDER if c in ranges}
                    except (KeyError, TypeError, ValueError, IndexError):
                        return self.fail(400, "ranges must be {FITC: [lo, hi], TRITC: [lo, hi]}")
                    if not ranges or not all(lo < hi for lo, hi in ranges.values()):
                        return self.fail(400, "Each range needs low < high.")
                try:
                    adjust_stack(name, file, ranges)
                except ValueError as err:
                    return self.fail(400, str(err))
                return self.send(200, folder_detail(name, path))
            if p == "/api/undo":
                # one image put back as it was saved: its saved brightness and contrast, applied as on step 3
                name, file = b.get("folder"), str(b.get("file") or "")
                path = scan_folders().get(name)
                if not config["output"] or not path:
                    return self.fail(400, "bad folder")
                with lock:
                    if job["current"] == name or name in job["queue"]:
                        return self.fail(409, "This folder is being processed. Wait for it to finish.")
                d = next((x for x in differences(name) if x["file"] == file), None)
                if not d or not d["undo"]:
                    return self.fail(400, "This image can't be put back from here.")
                try:
                    if d["stack"]:
                        adjust_stack(name, file, d["display"][0])
                    else:
                        r = d["display"][0]
                        was = ((read_info(out_dir(name)) or {}).get("adjusted") or {}).get(file) or {}
                        how = {file: {k: v for k, v in was.items() if k not in r}} if pipeline.ranges_only(was) == r else None
                        took_one = ((load_adjustments().get(name) or {}).get(file) or {}).get("source") == "suggested"
                        adjust_images(name, [file], None if r == {c: list(exp_settings()["display"][c]) for c in r} else r, None, how)
                        if took_one and ((how or {}).get(file) or {}).get("source") != "suggested":
                            learn_unaccept(name, file)
                except ValueError as err:
                    return self.fail(400, str(err))
                return self.send(200, folder_detail(name, path))
            if p == "/api/save":
                if not config["output"]:
                    return self.fail(400, "Choose a results folder first.")
                S = exp_settings()
                saved, skipped, failed, wrote = [], [], {}, {}
                with adjust_lock:
                    for name in b.get("folders", []):
                        path = scan_folders().get(name)
                        if not path:
                            continue
                        with lock:
                            busy = job["current"] == name or name in job["queue"]
                        status, info = pipeline.folder_status(path, work_dir(name), with_layout(S))
                        if busy or status != "done":
                            skipped.append(name)
                            continue
                        try:
                            images = image_names(work_dir(name))
                            r = pipeline.save_folder(work_dir(name), out_dir(name), pipeline.work_token(info))
                        except (OSError, ValueError) as e:      # the others are saved all the same
                            failed[name] = plain(e)
                            continue
                        saved.append(name)
                        new = {image_of(f, images) for f in r["written"]} - {None}
                        wrote[name] = dict(written=len(new), kept=len(images - new), files_written=len(r["written"]), files_kept=len(r["kept"]))
                    if saved:
                        pipeline.write_experiment_summary(config["output"], set(scan_folders()))
                rows = [folder_row(n, path) for n, path in scan_folders().items()]
                return self.send(200, dict(saved=saved, skipped=skipped, failed=failed, wrote=wrote, folders=rows))
            if p == "/api/plot/save":
                if not config["output"]:
                    return self.fail(400, "Choose a results folder first.")
                from cellpipe import plots
                try:
                    S = exp_settings()
                    saved = [n for n, path in scan_folders().items()
                             if pipeline.folder_status(path, out_dir(n), with_layout(S))[0] == "done"]
                    opts = b.get("opts", b)
                    files = plots.save(config["output"], opts, saved, load_figure(), name=b.get("name"),
                                       formats=["." + f for f in b.get("formats", ["png"])], panels=bool(b.get("panels")))
                    return self.send(200, {"files": files})
                except ValueError as e:
                    return self.fail(400, str(e))
            if p == "/api/plots/delete":
                if not config["output"]:
                    return self.fail(400, "Choose a results folder first.")
                from cellpipe import plots
                e = plots.saved_entry(config["output"], b.get("name"))
                if not e:
                    return self.fail(404, "That saved plot isn't there any more.")
                plots.remove_files(config["output"], e, trash=trash)
                return self.send(200, {"removed": e["name"]})
            if p == "/api/figure":
                if not config["output"]:
                    return self.fail(400, "Choose a results folder first.")
                f = clean_figure(b if isinstance(b, dict) else {})
                with lock:
                    os.makedirs(config["output"], exist_ok=True)
                    write_json(os.path.join(config["output"], FIGURE), f)
                return self.send(200, f)
            if p == "/api/report":      # the text of a problem report; the page shows it, nothing is sent
                return self.send(200, {"text": report.text(b.get("page") or {}, about_or_not(), b.get("problems") or [], known_names(),
                                                            b.get("steps") or [], about_folder(b.get("folder"), b.get("file"))),
                                       "url": report.REPO + "/issues/new"})
            if p == "/api/cancel":
                with lock:
                    job["total"] -= len(job["queue"])
                    job["queue"] = []
                    stacks_only.clear()
                    colony_jobs.clear()
                return self.send(200, job)
            if p == "/api/pick":
                if b.get("warm"):
                    warm_picker()
                    return self.send(200, {})
                return self.send(200, {"path": pick_folder(b.get("prompt", "Choose a folder"), b.get("start") or "")})
            if p == "/api/reveal":
                f, problem = to_reveal(b)
                if problem:
                    return self.fail(404, problem)
                show_in_finder(f)
                return self.send(200, {"ok": True})
            return self.fail(404, "not found")
        except survey.Stopped:
            return self.send(409, {"error": "Other folders were chosen.", "stopped": True})
        except Exception as e:
            traceback.print_exc()
            report.note_error()
            return self.fail(500, plain(e))


def who():
    """Which copy of the app this is: another one on this computer has its own folders and settings."""
    return {"app": "thb-confocal-process", "copy": _hash([os.path.realpath(CONFIG)])}


class Server(ThreadingHTTPServer):
    """On Windows, SO_REUSEADDR (Python's default for this server) lets a second program take a port that is in use, and
    the two then share its requests: there the port is taken only if it is free."""
    if os.name == "nt":
        allow_reuse_address = False

        def server_bind(self):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            super().server_bind()


def open_port():
    """A server on the usual port, or on the next free one if something else is there: (server, None).
    (None, port) if this same copy is running already."""
    for port in [PORT] if "CELLPIPE_PORT" in os.environ else range(PORT, PORT + 20):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/who", timeout=2) as r:
                if json.load(r) == who():
                    return None, port
            continue
        except urllib.error.HTTPError:      # something else answers there
            continue
        except (OSError, ValueError, http.client.HTTPException):
            pass
        try:
            return Server(("127.0.0.1", port), Handler), port
        except OSError:
            pass
    return None, None


def main():
    _loaded.set()
    load_config()
    survey.load_facts(os.path.join(os.path.dirname(CONFIG), FACTS))
    srv, port = open_port()
    url = f"http://127.0.0.1:{port}"
    if not port:
        print(f"The app can't start: port {PORT} is used by another program. Close that program, or restart the computer.")
        return 1
    if not srv:
        print(f"The app is already running. Opening {url}")
        if "--no-browser" not in sys.argv:
            webbrowser.open(url)
        return
    print(f"Microscopy Image Processing is running at {url}\n" + ("Quit in the page's top bar stops it." if os.environ.get("CELLPIPE_FROM_APP")
          else "Keep this window open while you use it. Quit in the page, Ctrl+C or closing this window stops it."), flush=True)
    srv.code = 0

    def warm():   # load matplotlib early; a new version counts as working once this and the page are up
        try:
            __import__("cellpipe.plots")
        except Exception:
            traceback.print_exc()
            report.note_error()
            if updates.trying():
                os._exit(1)     # start.py puts the previous version back
            return
        updates.confirm()
    threading.Thread(target=warm, daemon=True).start()
    if launcher.ensure(HERE, updates.VERSION) == "made":      # the app in Applications or the Start menu entry, started with Start.command or Start.bat
        print("Next time, open it from the Start menu: Microscopy Image Processing" if platform.system() == "Windows"
              else f"Next time, open it from Applications: {launcher.where()}", flush=True)
    threading.Thread(target=lambda: thumbs.cleanup(), daemon=True).start()     # old small copies; never holds up the start
    move_old_thumbs()
    if "--no-browser" not in sys.argv:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    srv.server_close()
    return srv.code


if __name__ == "__main__":
    sys.exit(main())
