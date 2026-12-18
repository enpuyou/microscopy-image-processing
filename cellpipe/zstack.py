"""Z-stack sums: every slice of a z-stack added up, per channel (Fiji: Z Project, Sum Slices).

For each z-stack in a scan folder (found by its slices, not its name), in <dest>/:
    images/SUM_<name>_composite.png             green + red (or the one that was recorded)
    images/SUM_<name>_composite_brightfield.png the same over brightfield
    images/SUM_<name>_green.png, _red.png       each channel alone, as for a capture (red only if it was recorded)
    (before 1.6: SUM_<name>.png and SUM_<name>_composite.png, see core.RENAMED)
    raw_oriented/SUM_<name>.tif       the turned sums, 32-bit, to measure or reopen in Fiji
and one entry in run_info.json's "zstacks". Nothing is counted on them: cells at different depths
overlap in a sum.

A stack is turned like the capture taken at the same stage position.

Single slices are shown straight from the scan file (slice_image); nothing is written for them.
"""
import io
import json
import math
import os
from datetime import datetime

import nd2
import numpy as np
import tifffile
from PIL import Image

from . import core, survey

# The range of the lab's hand-made SUM_ND Acquisition.png (A2_P1, 60 slices). A sum grows with the
# number of slices, so the range is scaled to each stack's own number.
SLICES = 60
DISPLAY = {"FITC": [12982, 111962], "TRITC": [18921, 64569]}
# Brightfield brightness differs a lot between sessions, so it is scaled by its own median. These
# factors give the same grey as the hand-made SUM_ND Acquisition_composite.png.
TD_RANGE = (-0.15339, 2.51494)
TD_STANDARD = [0, 255]
ORDER = ("FITC", "TRITC", "TD")
GEL = 1.34         # refractive index of a watery gel


def find(folder, ignore=()):
    """The .nd2 files in a folder with more than one slice."""
    return sorted((p for p in core.matching(folder, core.ND2)
                   if name_of(p) not in ignore and survey.read(p)["kind"] == "stack"), key=core.natural_key)


def name_of(path):
    return os.path.splitext(os.path.basename(path))[0]


def signature(path):
    return [os.path.basename(path), os.path.getsize(path)]


def add_slices(path, progress=None):
    """({channel: 2D uint32 sum}, info). Reads one slice at a time: a stack can be over 1 GB."""
    with nd2.ND2File(path) as f:
        extra = {k: n for k, n in f.sizes.items() if k not in "ZCYX" and n > 1}
        if extra:
            raise ValueError("has more than slices and channels (" + ", ".join(f"{k} {n}" for k, n in extra.items()) + ")")
        names = [c.channel.name for c in f.metadata.channels]
        n = f.sizes["Z"]
        total = None
        for i in range(n):
            a = np.asarray(f.read_frame(i))
            a = a.reshape((len(names),) + a.shape[-2:]).astype(np.uint32)
            total = a if total is None else total + a
            if progress:
                progress(i + 1, n)
        pos = f.frame_metadata(0).channels[0].position.stagePositionUm
        v = f.voxel_size()
        info = dict(slices=n, step_um=round(v.z, 3), um_per_px=round(v.x, 4), x=pos.x, y=pos.y)
    return dict(zip(names, total)), info


def depth_factor(na, immersion):
    """How much further the focus moves in the gel than the stage does. Light bends where it enters the
    gel, unless the lens is in something as dense. The middle of the two usual answers, for rays near the
    axis and for the outermost ones: 1.37 for a dry 10x lens (NA 0.45). 1 if the file doesn't say."""
    if not na or not immersion or na >= min(immersion, GEL):
        return 1.0
    outer = math.tan(math.asin(na / immersion)) / math.tan(math.asin(na / GEL))
    return round((GEL / immersion + outer) / 2, 3)


def slice_image(path, i, rotation, ranges, over):
    """One slice as a jpeg, turned like the sum. ranges: {channel: (black, full)}, over: on brightfield."""
    survey.must_be_here(path)
    with nd2.ND2File(path) as f:
        names = [c.channel.name for c in f.metadata.channels]
        a = np.array(f.read_frame(i))
    ch = dict(zip(names, a.reshape((len(names),) + a.shape[-2:])))
    ch = {c: core.rotate(ch[c], rotation) for c in ORDER if c in ch and (over if c == "TD" else c in ranges)}
    plain, composite = render(ch, ranges)
    b = io.BytesIO()
    Image.fromarray(plain if composite is None else composite).save(b, "JPEG", quality=93, subsampling=0)
    return b.getvalue()


def standard(slices, channels=("FITC", "TRITC"), display=None):
    """The standard display range for a stack with this many slices. display: the experiment's own
    range for single images, for scans without red; they have no hand-made image to match. A cell is
    in only some of the slices, so its sum per slice is lower: 1/6 and 1/4 of the range show
    JZ2_019's stacks (235 slices) well, from day 0 to day 6."""
    if display:
        return {c: [round(display[c][0] * slices / 6), round(display[c][1] * slices / 4)] for c in channels if c in display}
    return {c: [round(v * slices / SLICES) for v in DISPLAY[c]] for c in channels if c in DISPLAY}


def to8(a, lo, hi):
    return np.clip(np.rint((a.astype(float) - lo) / (hi - lo) * 255), 0, 255)


def grey(a):
    """Brightfield in standard greys, not clipped: 0 is black and 255 white in the standard picture."""
    med = float(np.median(a)) or 1.0
    return (a / med - TD_RANGE[0]) / (TD_RANGE[1] - TD_RANGE[0]) * 255


def brightfield(a, show=None):
    """show: (black, full) in standard greys, TD_STANDARD if not given. So one choice fits sums and single slices."""
    if show is None or list(show) == TD_STANDARD:
        med = float(np.median(a)) or 1.0
        return to8(a, TD_RANGE[0] * med, TD_RANGE[1] * med)
    return to8(grey(a), *show)


def adjusted(use, std):
    """Other than standard? Brightfield is in use only when it was changed, as in results from before it could be."""
    if use.get("TD") == TD_STANDARD:
        del use["TD"]
    return use != std


def render(sums, ranges):
    """(green + red, the same over brightfield) as RGB images. The second is None without brightfield."""
    shape = next(iter(sums.values())).shape
    g, r = (to8(sums[c], *ranges[c]) if c in sums else np.zeros(shape) for c in ("FITC", "TRITC"))
    plain = np.dstack([r, g, np.zeros(shape)])
    over = None
    if "TD" in sums:
        over = np.clip(plain + brightfield(sums["TD"], ranges.get("TD"))[..., None], 0, 255).astype(np.uint8)
    return plain.astype(np.uint8), over


def _replace(path, write):
    """Write next to the file, then swap it in: the old one may be hard-linked into the saved results."""
    tmp = f"{path}.tmp{os.path.splitext(path)[1]}"
    write(tmp)
    os.replace(tmp, path)


def channel(sums, ranges, c):
    """One channel of a sum alone, as RGB: green (FITC) or red (TRITC), as a capture's _green and _red."""
    v = to8(sums[c], *ranges[c]).astype(np.uint8)
    zero = np.zeros_like(v)
    return np.dstack([zero, v, zero] if c == "FITC" else [v, zero, zero])


def channel_png(dest, entry, c):
    """The PNG of one channel of a sum made before 1.6.1, which has none saved: drawn from its sums, not written."""
    b = io.BytesIO()
    Image.fromarray(channel(load_sums(dest, entry), entry["display"], c)).save(b, "PNG")
    return b.getvalue()


def _images(dest, stem, sums, ranges):
    """The sum's pictures. Returns True: the entry's "split", that it has the green and red alone (since 1.6.1)."""
    img = os.path.join(dest, "images")
    for im, end in zip(render(sums, ranges), ("_composite", "_composite_brightfield")):
        if im is not None:
            _replace(os.path.join(img, f"{stem}{end}.png"), Image.fromarray(im).save)
    for c, end in (("FITC", "_green"), ("TRITC", "_red")):
        if c in sums:
            _replace(os.path.join(img, f"{stem}{end}.png"), Image.fromarray(channel(sums, ranges, c)).save)
    return True


def _write_sums(dest, stem, sums, um):
    _replace(os.path.join(dest, "raw_oriented", f"{stem}.tif"), lambda p: tifffile.imwrite(
        p, np.stack(list(sums.values())).astype(np.float32), imagej=True, resolution=(1 / um, 1 / um),
        metadata={"axes": "CYX", "unit": "um"}))


def process(path, dest, positions, orientations, ranges=None, progress=None, tube=True, display=None, chosen=None):
    """Make one stack's files. Returns its entry for run_info.json. chosen: {"size", "turn"}, turned by hand."""
    from .pipeline import same_scan
    name = name_of(path)
    sums, info = add_slices(path, progress)
    sums = {c: sums[c] for c in ORDER if c in sums}
    if not set(sums) & set(DISPLAY):
        raise ValueError("has no green (FITC) or red (TRITC) channel")
    rot, like, cut = core.side_of(info.pop("x"), info.pop("y"), positions, orientations)
    hand = bool(chosen) and chosen.get("turn") is not None and same_scan(chosen, path)
    if hand:
        rot = int(chosen["turn"]) % 360
    sums = {c: core.rotate(a, rot) for c, a in sums.items()}
    std = standard(info["slices"], [c for c in sums if c in DISPLAY], display)
    use = {c: list((ranges or {}).get(c, std.get(c, TD_STANDARD))) for c in [*std, *(["TD"] if "TD" in sums else [])]}
    changed = adjusted(use, std)
    split = _images(dest, f"SUM_{name}", sums, use)
    um = info["um_per_px"]
    _write_sums(dest, f"SUM_{name}", sums, um)
    return dict(file=f"SUM_{name}", source=signature(path), channels=list(sums), rotation_ccw_deg=rot, like=like,
                **({"cut": cut} if cut is not None and tube else {}), **({"by_hand": True} if hand else {}),
                **info, display=use, standard=std, adjusted=changed, split=split,
                note="" if like or hand or cut is not None or not tube else "no capture at this stage position, so it wasn't turned")


def process_all(paths, dest, positions, orientations, adjustments=None, progress=None, tube=True, display=None, chosen=None):
    """Entries for all stacks. One that can't be read gets an entry with "error" and stops nothing."""
    out = []
    for i, p in enumerate(paths):
        n = name_of(p)
        say = progress and (lambda d, t, i=i, n=n: progress(i, n, d, t))
        try:
            out.append(process(p, dest, positions, orientations, (adjustments or {}).get(f"SUM_{n}"), say, tube, display, (chosen or {}).get(n)))
        except Exception as e:
            out.append(dict(file=f"SUM_{n}", source=signature(p), error=f"{e}" or type(e).__name__))
    return out


def load_sums(dest, entry):
    a = tifffile.imread(os.path.join(dest, "raw_oriented", entry["file"] + ".tif"))
    return dict(zip(entry["channels"], a.reshape((len(entry["channels"]),) + a.shape[-2:])))


def adjust(dest, file, ranges):
    """Redraw one stack with other display ranges (None = standard). Updates run_info.json."""
    from .pipeline import _write_info
    with open(os.path.join(dest, "run_info.json")) as fh:
        info = json.load(fh)
    e = next((z for z in info.get("zstacks") or [] if z["file"] == file and not z.get("error")), None)
    if not e:
        raise ValueError(f"{file} is not in this folder")
    std = e["standard"]
    use = {c: list((ranges or {}).get(c, std.get(c, TD_STANDARD))) for c in [*std, *(["TD"] if "TD" in e["channels"] else [])]}
    changed = adjusted(use, std)
    e.update(display=use, adjusted=changed, split=_images(dest, file, load_sums(dest, e), use))
    info.update(edited=datetime.now().isoformat(timespec="seconds"), edits=info.get("edits", 0) + 1)
    _write_info(dest, info)
    return e


def turn_by_hand(dest, file, rot, hand=True):
    """Turn a finished stack to rot (degrees counterclockwise from how it was scanned), from its own sums, so
    the slices needn't be added up again. Updates run_info.json."""
    from .pipeline import _write_info
    with open(os.path.join(dest, "run_info.json")) as fh:
        info = json.load(fh)
    e = next((z for z in info.get("zstacks") or [] if z["file"] == file and not z.get("error")), None)
    if not e:
        raise ValueError(f"{file} is not in this folder")
    sums = {c: core.rotate(a, (rot - e["rotation_ccw_deg"]) % 360) for c, a in load_sums(dest, e).items()}
    um = e["um_per_px"]
    _write_sums(dest, file, sums, um)
    e["split"] = _images(dest, file, sums, e["display"])
    if e.pop("colonies", None):       # their outlines are drawn on the sum as it was turned: to be found again
        for p in core.matching(os.path.join(dest, "colonies"), f"{file}.*"):
            os.remove(p)
    e.update(rotation_ccw_deg=rot, by_hand=hand, note="" if hand or e.get("like") or "cut" in e or rot else "no capture at this stage position, so it wasn't turned")
    info.update(edited=datetime.now().isoformat(timespec="seconds"), edits=info.get("edits", 0) + 1)
    _write_info(dest, info)
    return e


def missing(paths, info):
    """Stacks among the scans that the processed folder has no images of (or of another version)."""
    have = [z["source"] for z in (info or {}).get("zstacks") or []]
    return [name_of(p) for p in paths if signature(p) not in have]


def add_to_folder(src, dest, adjustments=None, progress=None, ignore=(), chosen=None):
    """Make the stacks of a folder whose captures are already processed, without touching those."""
    from .pipeline import _write_info, capture_positions, check_layout
    with open(os.path.join(dest, "run_info.json")) as fh:
        info = json.load(fh)
    layout = info["settings"].get("layout", "tube")
    info["zstacks"] = process_all(find(src, ignore), dest, capture_positions(src, ignore),
                                  check_layout(src, layout, ignore, chosen)[0], adjustments, progress, layout == "tube",
                                  info["settings"]["display"] if info.get("channels") == ["FITC"] else None, chosen)
    info.update(edited=datetime.now().isoformat(timespec="seconds"), edits=info.get("edits", 0) + 1)
    _write_info(dest, info)
    from . import colonies
    again = colonies.chosen(adjustments)
    if again:
        colonies.add_to_folder(src, dest, again, progress and (lambda n, d, t: progress(0, n, d, t)))
    return info["zstacks"]
