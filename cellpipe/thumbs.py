"""Small copies of the result images, for showing pages quickly. They are kept in the app's own cache on this
computer, never in a results folder (which may be shared), one folder per results folder:

    <cache>/thumbs/<hash of the results folder>/<image name>-<hash of the image's path, size and date>.jpg

A thumb is made when a page first asks for it, from the full picture in images/. A changed image has another
size or date, so it gets a new thumb by itself. cleanup() at start removes the folders of results not used for
a while, and then the least recently used ones while the cache is too big.
"""
import hashlib
import os
import re
import shutil
import sys
import threading
import time

from PIL import Image

SIDE = 480                 # as big as the page shows them
QUALITY = 88
KEEP_DAYS = 60
MAX_BYTES = 1 << 30        # 1 GB
USED = ".used"             # touched each time a results folder's thumbs are used
_HASH = re.compile(r"^[0-9a-f]{16}$")
_touched = {}


def _base(name, short):
    if sys.platform == "darwin":
        return os.path.expanduser(f"~/Library/Caches/{name}")
    if os.name == "nt":
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local"), name, "Cache")
    return os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), short)


def root():
    """The cache folder of thumbs on this computer. The cache of the app's name before 1.6.2 is moved here once."""
    own = os.environ.get("CELLPIPE_CACHE")
    if own:
        return os.path.join(os.path.abspath(own), "thumbs")
    base = _base("Microscopy Image Processing", "microscopy-image-processing")
    old = _base("THB Confocal Process", "thb-confocal-process")
    if os.path.isdir(old) and not os.path.exists(base):
        try:
            os.makedirs(os.path.dirname(base), exist_ok=True)
            os.rename(old, base)        # only small copies, made again when missing: nothing to lose if this fails
        except OSError:
            pass
    return os.path.join(os.path.abspath(base), "thumbs")


def _hash(text):
    return hashlib.sha1(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def folder_for(results):
    return os.path.join(root(), _hash(os.path.realpath(results)))


def path_for(results, picture):
    """Where the thumb of a picture goes: it changes when the picture does."""
    st = os.stat(picture)
    key = _hash(f"{os.path.realpath(picture)}|{st.st_size}|{st.st_mtime_ns}")
    name = re.sub(r"[^\w .-]", "_", os.path.splitext(os.path.basename(picture))[0])[:60]
    return os.path.join(folder_for(results), f"{name}-{key}.jpg")


def _used(folder):
    now = time.time()
    if now - _touched.get(folder, 0) > 60:
        _touched[folder] = now
        with open(os.path.join(folder, USED), "a", encoding="utf-8"):
            pass
        os.utime(os.path.join(folder, USED))


def get(results, picture):
    """The thumb of a picture (a PNG in a results folder) as JPEG bytes, made now if there is none yet."""
    out = path_for(results, picture)
    folder = os.path.dirname(out)
    if not os.path.isfile(out):
        os.makedirs(folder, exist_ok=True)
        with Image.open(picture) as im:
            im.thumbnail((SIDE, SIDE))
            tmp = f"{out}.{os.getpid()}.{threading.get_ident()}.tmp"
            im.convert("RGB").save(tmp, "JPEG", quality=QUALITY)
        try:
            os.replace(tmp, out)        # several requests at once: each writes its own, the last one wins
        except PermissionError:         # Windows: another request is reading the one there, which is as good
            os.remove(tmp)
    _used(folder)
    for i in range(10):
        try:
            with open(out, "rb") as fh:
                return fh.read()
        except PermissionError:         # Windows: another request is replacing it this moment
            if i == 9:
                raise
            time.sleep(0.05)


def cleanup(days=KEEP_DAYS, cap=MAX_BYTES, now=None):
    """Remove the thumbs of results folders not used for `days`, then the least recently used ones until the
    cache is under `cap` bytes. Only folders this module made (named by a hash) inside root() are touched.
    Returns the folders removed."""
    try:
        return _cleanup(days, cap, now)
    except OSError:         # a folder went away meanwhile: next start
        return []


def _cleanup(days, cap, now):
    r = root()
    if not os.path.isabs(r) or os.path.basename(r) != "thumbs" or len(r) < 10 or not os.path.isdir(r):
        return []
    now = now or time.time()
    folders = []
    for e in os.scandir(r):
        if not (_HASH.match(e.name) and e.is_dir(follow_symlinks=False)):
            continue
        try:
            used = os.stat(os.path.join(e.path, USED)).st_mtime
        except OSError:
            used = e.stat(follow_symlinks=False).st_mtime
        size = sum(f.stat(follow_symlinks=False).st_size for f in os.scandir(e.path) if f.is_file(follow_symlinks=False))
        folders.append([used, size, e.path])
    gone = [f for f in folders if now - f[0] > days * 86400]
    left = sorted((f for f in folders if f not in gone), key=lambda f: f[0])
    total = sum(f[1] for f in left)
    while left and total > cap:
        f = left.pop(0)
        total -= f[1]
        gone.append(f)
    for _, _, p in gone:
        shutil.rmtree(p, ignore_errors=True)
        _touched.pop(p, None)
    return [p for _, _, p in gone]
