"""THB Confocal Process web app: a local page to choose, check and process scan folders.

Start:   uv run app.py            (or double-click Start.command on a Mac)
Then open http://127.0.0.1:8765 (it opens by itself).

Only this computer can reach the page. Input folders are only read; everything is
written to the output folder chosen on the page.

Processing writes to a working copy (<output>/.cellpipe_work/<folder>); the page reviews and
adjusts that copy, and "Save" (step 4) copies it to <output>/<folder>. Plots use saved folders.
"""
import io
import json
import mimetypes
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

import numpy as np
import pandas as pd
from PIL import Image

from cellpipe import core, pipeline, updates

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
CONFIG = os.environ.get("CELLPIPE_CONFIG") or os.path.join(HERE, "app_config.json")   # last folders used on this computer
EXP_SETTINGS = "cellpipe_settings.json"            # per experiment, in its output folder
CHECKS = "cellpipe_checks.json"                    # which steps a person has looked at, per folder
SOURCE = "cellpipe_source.json"                    # which scan folder a results folder belongs to
FIGURE = "cellpipe_figure.json"                    # plot names, order, left-out folders and captures, labels
ADJUST = "cellpipe_adjustments.json"               # per-capture display ranges, per folder
WORK = ".cellpipe_work"                            # working copies, inside the output folder
PORT = int(os.environ.get("CELLPIPE_PORT", 8765))

lock = threading.Lock()
config = {"input": "", "output": "", "recent": []}
job = {"running": False, "queue": [], "current": None, "done": [], "errors": {}, "step": 0, "steps": 0,
       "message": "", "started": None}
layout_cache = {}    # (path, signature) -> (orientations, warnings, n)
preview_cache = {}   # (path, file, kind, rot) -> jpeg bytes
adjust_lock = threading.Lock()
ij_engine = None


# ---------- config and settings

def load_config():
    try:
        config.update(json.load(open(CONFIG)))
    except (OSError, ValueError):
        pass


def save_config():
    with open(CONFIG, "w") as fh:
        json.dump(config, fh, indent=2)


def exp_settings():
    try:
        return pipeline.settings_with_defaults(json.load(open(os.path.join(config["output"], EXP_SETTINGS))))
    except (OSError, ValueError, TypeError):
        return pipeline.settings_with_defaults()


def results_owner(out):
    """The scan folder a results folder belongs to: from cellpipe_source.json, or else (results made
    before that file existed) from where its processed folders came from. None if it has no results."""
    try:
        return json.load(open(os.path.join(out, SOURCE)))["input"]
    except (OSError, ValueError, TypeError, KeyError):
        pass
    import glob
    for ri in glob.glob(os.path.join(out, "*", "run_info.json")) + glob.glob(os.path.join(out, WORK, "*", "run_info.json")):
        try:
            src = json.load(open(ri)).get("source")
        except (OSError, ValueError):
            continue
        if src:
            return os.path.dirname(src.rstrip("/"))
    return None


def same_folder(a, b):
    return os.path.realpath(os.path.expanduser(a)).rstrip("/") == os.path.realpath(os.path.expanduser(b)).rstrip("/")


def claim_results():
    """Note in the results folder which scan folder it is for."""
    if config["input"] and config["output"]:
        os.makedirs(config["output"], exist_ok=True)
        with open(os.path.join(config["output"], SOURCE), "w") as fh:
            json.dump({"input": config["input"], "name": os.path.basename(config["input"])}, fh, indent=2)


def trash(path):
    """Move a file to the Trash (Recycle Bin on Windows) instead of deleting it."""
    if platform.system() == "Windows":
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Add-Type -AssemblyName Microsoft.VisualBasic; [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile("
                        f"'{path}', 'OnlyErrorDialogs', 'SendToRecycleBin')"], check=True)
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
    try:
        f = json.load(open(os.path.join(config["output"], FIGURE)))
        return f if isinstance(f, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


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
    with open(os.path.join(config["output"], EXP_SETTINGS), "w") as fh:
        json.dump(pipeline.settings_with_defaults(s), fh, indent=2)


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
    child, parent = os.path.realpath(child), os.path.realpath(parent)
    return child == parent or child.startswith(parent + os.sep)


def load_checks():
    try:
        return json.load(open(os.path.join(config["output"], CHECKS)))
    except (OSError, ValueError, TypeError):
        return {}


def _hash(x):
    import hashlib
    return hashlib.sha1(json.dumps(x).encode()).hexdigest()[:12]


def check_token(step, path, info):
    """A mark counts only for what was looked at: the same input files, by name and size
    (positions), or the same processing run (images and counts). Without the scans (results
    only) the files are the ones recorded when the folder was processed."""
    if step == "positions":
        sig = pipeline.inputs_signature(path) if path else (info or {}).get("inputs") or []
        return _hash([list(x[:2]) for x in sig])
    return (info or {}).get("finished")


def check_ok(step, mark, path, info):
    """Does a stored mark still count? Marks made before sizes-only tokens hashed the full
    signature (with modification times); those still count while the files are unchanged."""
    if not mark:
        return False
    if mark == check_token(step, path, info):
        return True
    if step == "positions":
        sig = pipeline.inputs_signature(path) if path else (info or {}).get("inputs") or []
        return mark == _hash(sig)
    return False


# ---------- scan folders

def scans():
    """Scan folders in the input folder: {name: path}. Empty if there is none or it isn't connected."""
    if not config["input"] or not os.path.isdir(config["input"]):
        return {}
    return {os.path.basename(p.rstrip("/")): p for p in pipeline.find_scan_folders(config["input"])}


def result_names():
    """Folders the results folder has results for (saved, or a working copy)."""
    if not config["output"] or not os.path.isdir(config["output"]):
        return []
    import glob
    names = {os.path.basename(os.path.dirname(r)) for r in
             glob.glob(os.path.join(config["output"], "*", "run_info.json")) +
             glob.glob(os.path.join(config["output"], WORK, "*", "run_info.json"))}
    return sorted(names, key=core.natural_key)


def results_only():
    """No scans to read (not chosen, not connected, or none found) but results to look at: the
    app shows the results read-only and can't process, adjust, check or save."""
    return not scans() and bool(result_names())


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
    sig = json.dumps(pipeline.inputs_signature(path))
    key = (path, sig)
    if key not in layout_cache:
        layout_cache[key] = pipeline.check_layout(path)
    return layout_cache[key]


def parse_name(name):
    """A3_P1 -> condition A, sample 3, position P1 (best effort)."""
    head, _, pos = name.partition("_")
    cond = "".join(c for c in head if c.isalpha()) or head
    sample = head[len(cond):]
    return cond, sample, pos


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
    try:
        return json.load(open(os.path.join(config["output"], ADJUST)))
    except (OSError, ValueError, TypeError):
        return {}


def save_adjustments(a):
    p = os.path.join(config["output"], ADJUST)
    with open(p + ".tmp", "w") as fh:
        json.dump(a, fh, indent=2)
    os.replace(p + ".tmp", p)


def read_info(d):
    try:
        return json.load(open(os.path.join(d, "run_info.json")))
    except (OSError, ValueError):
        return None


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


def folder_row(name, path):
    ori, warnings, n = layout(path, name)
    S = exp_settings()
    status, info = pipeline.folder_status(path, review_dir(name), S) if config["output"] else ("new", None)
    cond, sample, pos = parse_name(name)
    used = [k for k, o in ori.items() if o["use"]]
    row = dict(name=name, path=path, condition=cond, sample=sample, position=pos, n=n, used=len(used),
               cuts=len({o["cut"] for o in ori.values()}), retakes=sum(1 for o in ori.values() if not o["use"]),
               layout_warnings=[w for w in warnings if not w.startswith("retakes at one spot")],
               retake_notes=[w for w in warnings if w.startswith("retakes at one spot")], status=status, qc=0, green=None, red=None,
               saved=saved_state(name, path, S, status, info) if config["output"] else "none",
               adjusted=len((info or {}).get("adjusted") or {}))
    marks = load_checks().get(name, {}) if config["output"] else {}
    row["checks"] = {k: check_ok(k, marks.get(k), path, info) for k in ("positions", "images")}
    row["checked_at"] = {k: marks.get(k + "_at") if row["checks"][k] else None for k in ("positions", "images")}
    row["saved_at"] = (read_info(out_dir(name)) or {}).get("saved") if row["saved"] != "none" else None
    seen = marks.get("seen") or {}
    # captures opened on step 3; they belong to one processing run and clear when it's processed again
    row["seen"] = seen.get("files", []) if info and seen.get("token") == check_token("images", path, info) else []
    if info:
        sp = os.path.join(review_dir(name), "summary.csv")
        if os.path.exists(sp):
            s = pd.read_csv(sp)
            u = s[s["use"]]
            row.update(green=round(float(u["green_count"].mean()), 1), red=round(float(u["red_count"].mean()), 1),
                       qc=int((s["qc_flags"].fillna("") != "").sum()), finished=info.get("finished"),
                       version=pipeline.work_token(info))
    return row


def folder_detail(name, path):
    ori, warnings, n = layout(path, name)
    caps = []
    for f, o in ori.items():
        caps.append(dict(file=f, cut=o["cut"], rot=o["rot"], angle=round(o["angle"], 1), dx=round(o["dx"]),
                         dy=round(o["dy"]), use=o["use"], retake_of=o["retake_of"], flags=o["flags"]))
    caps.sort(key=lambda c: core.natural_key(c["file"]))
    d = folder_row(name, path)
    d.update(captures=caps)
    rd = review_dir(name)
    sp = os.path.join(rd, "summary.csv")
    d["rel"] = os.path.relpath(rd, config["output"]) if config["output"] else name
    if d["status"] != "new" and os.path.exists(sp):
        s = pd.read_csv(sp).replace({np.nan: None})
        d["summary"] = s.to_dict("records")
        d["warnings_all"] = [w for w in open(os.path.join(rd, "warnings.txt")).read().splitlines() if w]
        d["run_info"] = json.load(open(os.path.join(rd, "run_info.json")))
        d["files"] = sorted(os.path.relpath(os.path.join(r, f), rd)
                            for r, _, fs in os.walk(rd) for f in fs if "thumbs" not in r)
    return d


def preview(path, file, kind):
    """Oriented thumbnail made straight from the raw file (for folders not processed yet)."""
    ori = layout(path)[0]
    rot = ori[file]["rot"]
    key = (path, file, kind, rot)
    if key not in preview_cache:
        ch = core.load(os.path.join(path, file + ".nd2"))[0]
        ch = {k: core.rotate(v, rot) for k, v in ch.items()}
        S = exp_settings()
        if kind == "td" and "TD" in ch:
            arr = core.td8(ch["TD"])
        else:
            arr = core.composite(core.display8(ch["FITC"], "FITC", S["display"]),
                                 core.display8(ch["TRITC"], "TRITC", S["display"]))
        im = Image.fromarray(arr)
        im.thumbnail((pipeline.THUMB, pipeline.THUMB))
        b = io.BytesIO()
        im.convert("RGB").save(b, "JPEG", quality=85)
        preview_cache[key] = b.getvalue()
    return preview_cache[key]


# ---------- processing job

def run_job():
    S = exp_settings()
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
            # a fresh working copy: its TIFFs may be hard-linked into the saved folder, so they are
            # never rewritten in place
            shutil.rmtree(work_dir(name), ignore_errors=True)
            pipeline.process_folder(path, work_dir(name), S, progress, ij, load_adjustments().get(name, {}))
            with lock:
                job["done"].append(name)
                job["errors"].pop(name, None)
        except Exception as e:
            traceback.print_exc()
            with lock:
                job["errors"][name] = f"{type(e).__name__}: {e}"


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
    return w


# ---------- folder picking

def pick_folder(prompt):
    if platform.system() != "Darwin":
        return None
    r = subprocess.run(["osascript", "-e", f'POSIX path of (choose folder with prompt "{prompt}")'],
                       capture_output=True, text=True)
    return r.stdout.strip().rstrip("/") or None if r.returncode == 0 else ""


def list_dirs(path):
    path = os.path.expanduser(path or "~")
    if not os.path.isdir(path):
        path = os.path.dirname(path)
    try:
        subs = sorted(d for d in os.listdir(path) if not d.startswith(".") and os.path.isdir(os.path.join(path, d)))
    except OSError:
        subs = []
    roots = ["/Volumes/" + v for v in sorted(os.listdir("/Volumes"))] if os.path.isdir("/Volumes") else []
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

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        p = unquote(u.path)
        try:
            if p == "/" or p.startswith("/web/"):
                f = os.path.join(WEB, "index.html" if p == "/" else p[5:])
                if not inside(f, WEB) or not os.path.isfile(f):
                    return self.fail(404, "not found")
                return self.send(200, open(f, "rb").read(), mimetypes.guess_type(f)[0] or "text/plain")
            if p == "/api/update":
                return self.send(200, updates.status(now=q.get("now") == "1"))
            if p == "/api/state":
                with lock:
                    j = dict(job)
                return self.send(200, dict(config=config, settings=exp_settings(), defaults=pipeline.DEFAULTS,
                                           results_only=results_only(),
                                           output_missing=bool(config["output"]) and not os.path.isdir(config["output"]),
                                           input_missing=bool(config["input"]) and not os.path.isdir(config["input"]),
                                           figure=load_figure() if config["output"] else {},
                                           results_home=os.path.join(os.path.expanduser("~"), "Documents", "THB Confocal Process results"),
                                           java=java_available(), job=j, platform=platform.system()))
            if p == "/api/folders":
                rows = [folder_row(n, path) for n, path in scan_folders().items()]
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
                return self.send(200, preview(path, q["file"], q.get("kind", "td")), "image/jpeg", cache=True)
            if p == "/api/plot":
                if not config["output"]:
                    return self.fail(400, "Choose a results folder first.")
                from cellpipe import plots
                opts = json.loads(q.get("p", "{}"))
                S = exp_settings()
                saved = [n for n, path in scan_folders().items()
                         if pipeline.folder_status(path, out_dir(n), S)[0] == "done"]
                try:
                    svg, table, info = plots.render(config["output"], opts, saved, load_figure())
                except ValueError as e:
                    return self.fail(400, str(e))
                missing = [n for n in scan_folders() if n not in info["folders"] and n not in info["hidden"]]
                saved = plots.saved_state(plots.saved_list(config["output"]), opts, load_figure(), info["data"])
                return self.send(200, dict(svg=svg, table=table.replace({np.nan: None}).to_dict("records"),
                                           stem=plots.file_stem(opts), missing=missing, saved_as=saved, **info))
            if p == "/api/methods":
                if not config["output"]:
                    return self.fail(400, "Choose a results folder first.")
                from cellpipe import methods
                S = exp_settings()
                names = [n for n, path in scan_folders().items()
                         if pipeline.folder_status(path, out_dir(n), S)[0] == "done"]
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
            if p.startswith("/rev/"):
                name, _, rest = p[5:].partition("/")
                base = review_dir(name) if config["output"] and name in scan_folders() else None
                f = os.path.join(base or "", rest)
                if not base or not inside(f, base) or not os.path.isfile(f):
                    return self.fail(404, "not found")
                return self.send(200, open(f, "rb").read(), mimetypes.guess_type(f)[0] or "application/octet-stream")
            if p == "/api/raw":
                # the turned 12-bit green and red channels of one capture, for previewing display ranges
                name, file = q.get("folder", ""), q.get("file", "")
                f = os.path.join(review_dir(name), "raw_oriented", file + ".tif") if name in scan_folders() else ""
                if not f or not inside(f, review_dir(name)) or not os.path.isfile(f):
                    return self.fail(404, "not found")
                import tifffile
                a = tifffile.imread(f)
                body = np.ascontiguousarray(a[:2].astype("<u2")).tobytes()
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
        except Exception as e:
            traceback.print_exc()
            return self.fail(500, f"{type(e).__name__}: {e}")

    def do_POST(self):
        p = urlparse(self.path).path
        try:
            b = self.body()
            if p == "/api/update":
                # JSON only: a page from another site can't send that to this app
                if "application/json" not in (self.headers.get("Content-Type") or ""):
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
            if p == "/api/config":
                inp = os.path.expanduser(b.get("input", config["input"]) or "").rstrip("/")
                out = os.path.expanduser(b.get("output", config["output"]) or "").rstrip("/")
                if inp and not os.path.isdir(inp):
                    return self.fail(400, f"Input folder not found: {inp}")
                if inp and out and inside(out, inp):
                    return self.fail(400, "The output folder can't be inside the input folder. Choose a separate folder.")
                if inp and out and inside(inp, out):
                    return self.fail(400, "The input folder can't be inside the output folder.")
                owner = results_owner(out) if inp and out and os.path.isdir(out) else None
                if owner and not same_folder(owner, inp) and not b.get("force"):
                    return self.send(409, {"error": f"This results folder has results from another scan folder: {owner}",
                                           "owner": owner})
                with lock:
                    if job["running"]:
                        return self.fail(409, "Wait for processing to finish before changing folders.")
                    config.update(input=inp, output=out)
                    if inp:
                        config["recent"] = ([dict(input=inp, output=out)] +
                                            [r for r in config["recent"] if r["input"] != inp])[:6]
                    save_config()
                    if inp and out and os.path.isdir(out):
                        claim_results()
                return self.send(200, config)
            if p == "/api/settings":
                if not config["output"]:
                    return self.fail(400, "Choose an output folder first.")
                s = pipeline.settings_with_defaults(b)
                if s["engine"] == "imagej" and not java_available():
                    return self.fail(400, "Fiji needs Java 21 for Apple Silicon (brew install openjdk@21).")
                s["min_size"] = max(0, int(s["min_size"]))
                for c, (lo, hi) in s["display"].items():
                    if not 0 <= lo < hi:
                        return self.fail(400, f"{c} display range must be low < high")
                save_exp_settings(s)
                return self.send(200, exp_settings())
            if p == "/api/process":
                if not config["output"]:
                    return self.fail(400, "Choose an output folder first.")
                if results_only():
                    return self.fail(400, "The scans aren't here, so nothing can be processed. Connect them, or choose them on step 1.")
                names = [n for n in b.get("folders", []) if n in scan_folders()]
                claim_results()
                with lock:
                    job["queue"] += [n for n in names if n not in job["queue"] and n != job["current"]]
                    if not job["running"] and job["queue"]:
                        job.update(running=True, done=[], started=time.time())
                        threading.Thread(target=run_job, daemon=True).start()
                return self.send(200, job)
            if p == "/api/seen":
                name, file = b.get("folder"), b.get("file")
                path = scan_folders().get(name)
                if not config["output"] or not path or not isinstance(file, str):
                    return self.fail(400, "bad capture")
                info = pipeline.folder_status(path, review_dir(name), exp_settings())[1]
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
                    with open(os.path.join(config["output"], CHECKS), "w") as fh:
                        json.dump(c, fh, indent=2)
                return self.send(200, {"seen": files})
            if p == "/api/check":
                name, step = b.get("folder"), b.get("step")
                path = scan_folders().get(name)
                if not config["output"] or not path or step not in ("positions", "images"):
                    return self.fail(400, "bad check")
                info = pipeline.folder_status(path, review_dir(name), exp_settings())[1]
                if step != "positions" and not info:
                    return self.fail(400, "Process this folder first.")
                with lock:
                    c = load_checks()
                    on = b.get("on", True)
                    c.setdefault(name, {})[step] = check_token(step, path, info) if on else None
                    c[name][step + "_at"] = time.strftime("%Y-%m-%dT%H:%M:%S") if on else None
                    os.makedirs(config["output"], exist_ok=True)
                    with open(os.path.join(config["output"], CHECKS), "w") as fh:
                        json.dump(c, fh, indent=2)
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
                if ranges is not None:
                    try:
                        ranges = {c: [int(ranges[c][0]), int(ranges[c][1])] for c in ("FITC", "TRITC")}
                    except (KeyError, TypeError, ValueError, IndexError):
                        return self.fail(400, "ranges must be {FITC: [lo, hi], TRITC: [lo, hi]}")
                    if not all(-65535 <= lo < hi <= 131071 for lo, hi in ranges.values()):
                        return self.fail(400, "Each range needs low < high.")
                    if ranges == {c: list(S["display"][c]) for c in ("FITC", "TRITC")}:
                        ranges = None   # same as the experiment's: not an adjustment
                with adjust_lock:
                    try:
                        w = ensure_work(name)
                    except ValueError as e:
                        return self.fail(400, str(e))
                    files = list(pd.read_csv(os.path.join(w, "summary.csv"))["file"]) if b.get("all") else [file]
                    adj = load_adjustments()
                    for fn in files:
                        pipeline.adjust_capture(w, fn, ranges, S, engine(S))
                        if ranges:
                            adj.setdefault(name, {})[fn] = ranges
                        else:
                            adj.get(name, {}).pop(fn, None)
                    if not adj.get(name):
                        adj.pop(name, None)
                    save_adjustments(adj)
                return self.send(200, folder_detail(name, path))
            if p == "/api/save":
                if not config["output"]:
                    return self.fail(400, "Choose a results folder first.")
                S = exp_settings()
                saved, skipped = [], []
                with adjust_lock:
                    for name in b.get("folders", []):
                        path = scan_folders().get(name)
                        if not path:
                            continue
                        with lock:
                            busy = job["current"] == name or name in job["queue"]
                        status, info = pipeline.folder_status(path, work_dir(name), S)
                        if busy or status != "done":
                            skipped.append(name)
                            continue
                        pipeline.save_folder(work_dir(name), out_dir(name), pipeline.work_token(info))
                        saved.append(name)
                    if saved:
                        pipeline.write_experiment_summary(config["output"])
                rows = [folder_row(n, path) for n, path in scan_folders().items()]
                return self.send(200, dict(saved=saved, skipped=skipped, folders=rows))
            if p == "/api/plot/save":
                if not config["output"]:
                    return self.fail(400, "Choose a results folder first.")
                from cellpipe import plots
                try:
                    S = exp_settings()
                    saved = [n for n, path in scan_folders().items()
                             if pipeline.folder_status(path, out_dir(n), S)[0] == "done"]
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
                    with open(os.path.join(config["output"], FIGURE), "w") as fh:
                        json.dump(f, fh, indent=2)
                return self.send(200, f)
            if p == "/api/cancel":
                with lock:
                    job["queue"] = []
                return self.send(200, job)
            if p == "/api/pick":
                return self.send(200, {"path": pick_folder(b.get("prompt", "Choose a folder"))})
            if p == "/api/reveal":
                f = os.path.join(config["output"], b.get("path", ""))
                if not config["output"] or not inside(f, config["output"]) or not os.path.exists(f):
                    return self.fail(404, "not found")
                if platform.system() == "Darwin":
                    subprocess.run(["open", "-R", f] if os.path.isfile(f) else ["open", f])
                elif platform.system() == "Windows":
                    os.startfile(f)
                else:
                    subprocess.run(["xdg-open", f])
                return self.send(200, {"ok": True})
            return self.fail(404, "not found")
        except Exception as e:
            traceback.print_exc()
            return self.fail(500, f"{type(e).__name__}: {e}")


def main():
    load_config()
    url = f"http://127.0.0.1:{PORT}"
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        print(f"The app is already running (or port {PORT} is busy). Opening {url}")
        webbrowser.open(url)
        return
    print(f"THB Confocal Process is running at {url}\nKeep this window open while you use it. Press Ctrl+C to stop.")
    srv.code = 0

    def warm():   # load matplotlib early; a new version counts as working once this and the page are up
        try:
            __import__("cellpipe.plots")
        except Exception:
            traceback.print_exc()
            if updates.trying():
                os._exit(1)     # start.py puts the previous version back
            return
        updates.confirm()
    threading.Thread(target=warm, daemon=True).start()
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
