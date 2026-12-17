"""One-time move of the small copies that results made before 1.6 hold in images/thumbs/ into the app's cache.

This exists only for results made before version 1.6, which wrote <folder>/images/thumbs/*.jpg. Processing no longer
writes them, so new results never need it. Once a results folder is done it is written down in the cache
(MARK), and from then on the only cost is one look at that list: no folder is opened again. Remove this module (and
its one call in app.py) in a later release, when no results from before 1.6 are left; don't make it a routine check.

For each <results>/<folder>/images/thumbs/ and <results>/.cellpipe_work/<folder>/images/thumbs/, a JPEG the app made
(<image>.jpg, <image>_TD.jpg, <image>_outlines.jpg, <image>_composite.jpg of an image or z-stack sum of that folder) goes
to the cache as the thumb of its full picture (thumbs.path_for), if the picture is there and not newer than it;
otherwise it is deleted. Anything else in thumbs/ stays, and the folder is removed only when empty. Its entries in
run_info.json's "files" go. Nothing else is touched: no scan, nothing outside images/thumbs/.
"""
import json
import os
import shutil
import threading

from . import core, thumbs

MARK = "old_thumbs_moved.json"      # next to the thumbs in the cache: {"done": [hash of a results folder]}
WORK = ".cellpipe_work"
_lock = threading.Lock()
_done = None                         # MARK as read, once per run of the app


def _mark_file():
    return os.path.join(os.path.dirname(thumbs.root()), MARK)


def _read_done():
    global _done
    if _done is None:
        try:
            with open(_mark_file(), encoding="utf-8") as fh:
                _done = set(json.load(fh).get("done") or [])
        except (OSError, ValueError, AttributeError):
            _done = set()
    return _done


def _write_done(key):
    done = _read_done() | {key}
    f = _mark_file()
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"done": sorted(done)}, fh)
    os.replace(f + ".tmp", f)
    _done.add(key)


def is_done(results):
    """Was this results folder done? One look at the list in the cache, nothing else."""
    return os.path.basename(thumbs.folder_for(results)) in _read_done()


def migrate_old_thumbs(results, lock=None):
    """Move the old small copies of one results folder into the cache, once. lock: held while run_info.json is
    rewritten, so a save of that folder can't happen at the same time. Returns how many were moved, or None when it
    was done before or can't be done now (not connected, read-only, a file in use): then it is tried at the next open."""
    with _lock:
        key = os.path.basename(thumbs.folder_for(results))
        if key in _read_done():
            return None
        if not os.path.isdir(results):
            return None                 # not connected: next time
        try:
            if not os.access(results, os.W_OK):
                return None             # read-only: next time
            moved = 0
            for d in _result_folders(results):
                moved += _one(results, d, lock)
            _write_done(key)
            return moved
        except OSError:
            return None


def _result_folders(results):
    for base in (results, os.path.join(results, WORK)):
        try:
            entries = list(os.scandir(base))
        except FileNotFoundError:
            continue
        for e in entries:
            if e.is_dir(follow_symlinks=False) and not e.name.startswith(".") and \
                    os.path.isdir(os.path.join(e.path, "images", "thumbs")):
                yield e.path


# the small copy's ending -> its full picture's ending, now (core.result_file finds the one of the old name)
ENDS = (("_outlines.jpg", "_outlines.png"), ("_TD.jpg", "_brightfield.png"), ("_composite.jpg", "_composite_brightfield.png"),
        (".jpg", "_composite.png"))


def _one(results, d, lock):
    from .pipeline import result_names, _write_info
    t = os.path.join(d, "images", "thumbs")
    names, moved = result_names(d), 0
    for f in os.listdir(t):
        src = os.path.join(t, f)
        end = next(((a, b) for a, b in ENDS if f.endswith(a) and f[:-len(a)] in names), None)
        if not end or not os.path.isfile(src) or os.path.islink(src):
            continue                    # not the app's: stays
        pic = core.result_file(os.path.join(d, "images", f[:-len(end[0])] + end[1]))
        if os.path.isfile(pic) and os.stat(src).st_mtime >= os.stat(pic).st_mtime - 2:
            dest = thumbs.path_for(results, pic)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if os.path.exists(dest):
                os.remove(src)
            else:
                try:
                    os.rename(src, dest)
                except OSError:         # another drive: copy, then delete
                    shutil.copy2(src, dest + ".tmp")
                    os.replace(dest + ".tmp", dest)
                    os.remove(src)
            moved += 1
        else:
            os.remove(src)              # its picture is gone or newer: of no use
    try:
        os.rmdir(t)                     # only when empty
    except OSError:
        pass
    ri = os.path.join(d, "run_info.json")
    with lock or threading.Lock():
        info = core.read_json(ri)
        if isinstance(info, dict) and isinstance(info.get("files"), list):
            keep = [x for x in info["files"] if not str(x).replace("\\", "/").startswith("images/thumbs/") or os.path.exists(os.path.join(d, x))]
            if keep != info["files"]:
                info["files"] = keep
                _write_info(d, info)
    return moved
