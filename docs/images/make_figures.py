"""Figures for the README and docs, drawn from made-up data.

    uv run python docs/images/make_figures.py

Nothing here comes from the lab's scans. The images are synthetic colonies (soft discs of light on a
noisy gel, some with a dead patch), and the plots are drawn by cellpipe/plots.py from results folders
of made-up numbers written to a temporary folder. The image steps use the app's own code: the display
range (core.display8), the turn (core.rotate), the threshold (particles_py, a port of Fiji's "Default
dark"), Analyze Particles, and the outlines the app draws (pipeline._outline: white = green, magenta = red).
A fixed seed makes every run give the same pictures.
"""
import json
import math
import os
import sys
import tempfile

import numpy as np
import pandas as pd
from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from cellpipe import core, particles_py, pipeline, plots  # noqa: E402  (plots also sets the publication style)

# The public docs describe the method in general terms: the plot notes say "center side" rather than naming the sample.
_note = plots._note
plots._note = lambda fig, text, *a, **k: _note(fig, text.replace("tube center side", "center side"), *a, **k)

plt = plots.plt
OUT = os.path.dirname(os.path.abspath(__file__))
INK = plots.INK
GREY = "#6B6B6B"
WIDTH_PX = 1600          # strips and plots are about this wide


# ------------------------------------------------------------------ saving
def save(fig, name, width=WIDTH_PX, colors=256):
    """Save at about `width` pixels wide, then reduce to a palette so the file stays small."""
    path = os.path.join(OUT, name)
    fig.canvas.draw()
    bb = fig.get_tightbbox(fig.canvas.get_renderer())
    dpi = width / (bb.width + 0.2)
    fig.savefig(path, dpi=dpi, bbox_inches="tight", pad_inches=0.1, facecolor="white")
    plt.close(fig)
    im = Image.open(path).convert("RGB")
    im.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(path, optimize=True)
    print(f"{name}: {im.size[0]}x{im.size[1]}, {os.path.getsize(path) // 1024} KB")


# ------------------------------------------------------------------ made-up scans
SIZE = 512


def disc(shape, x, y, r, ar=1.0, angle=0.0):
    """Soft-edged ellipse, 1 inside and falling off over about a pixel at the edge."""
    yy, xx = np.mgrid[:shape[0], :shape[1]].astype(float)
    c, s = math.cos(angle), math.sin(angle)
    u, v = (xx - x) * c + (yy - y) * s, -(xx - x) * s + (yy - y) * c
    d = np.sqrt((u / (r * ar)) ** 2 + (v / r) ** 2)
    return 1 / (1 + np.exp(np.clip((d - 1) * r * 1.6, -50, 50)))


def colonies_image(seed=7):
    """Green (all bacteria) and red (dead) 12-bit channels, as the tube center (left) to outer wall (right)
    should look once turned: colonies thin out toward the wall, and more of them are part dead there."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[:SIZE, :SIZE]
    green = rng.normal(380, 55, (SIZE, SIZE)) + 120 * np.exp(-((xx - 140) ** 2 + (yy - 300) ** 2) / 9e4)
    red = rng.normal(820, 70, (SIZE, SIZE))
    placed = []
    while len(placed) < 46:
        x, y = rng.uniform(20, SIZE - 20), rng.uniform(20, SIZE - 20)
        if rng.random() > 1.15 - x / SIZE * 0.85 and rng.random() < 0.85:     # denser toward the center
            continue
        r = float(np.clip(rng.lognormal(np.log(7.5), 0.45), 3, 22))
        if any(math.dist((x, y), (px, py)) < r + pr + 4 for px, py, pr in placed):
            continue
        placed.append((x, y, r))
        d = disc((SIZE, SIZE), x, y, r, rng.uniform(1, 1.5), rng.uniform(0, math.pi))
        light = rng.uniform(1700, 3900)
        texture = 1 + 0.18 * rng.standard_normal((SIZE, SIZE))
        green += d * light * texture
        p_dead = 0.12 + 0.6 * (x / SIZE) ** 1.5
        if rng.random() < p_dead:      # part of the colony dead, on one side
            a = rng.uniform(0, 2 * math.pi)
            share = rng.uniform(0.35, 0.8)
            dx, dy = math.cos(a) * r * (1 - share), math.sin(a) * r * (1 - share)
            dead = disc((SIZE, SIZE), x + dx, y + dy, r * share) * d
            red += dead * rng.uniform(1700, 3200) * texture
    for _ in range(14):               # scattered dead cells on their own, more toward the wall
        x, y = SIZE * rng.uniform(0.3, 1) ** 0.6, rng.uniform(10, SIZE - 10)
        red += disc((SIZE, SIZE), x, y, rng.uniform(1.5, 3.2)) * rng.uniform(1600, 3000)
    clip = lambda a: np.clip(a, 0, 4095).astype(np.uint16)
    return clip(green), clip(red)


def counted(g_raw, r_raw):
    """What the app does on step 3 with its default settings: display range, threshold on the 8-bit image,
    Analyze Particles, outlines. Returns (composite, overlay, green mask, red mask, green n, red n)."""
    S = pipeline.settings_with_defaults()
    ranges = S["display"]
    g8, r8 = core.display8(g_raw, "FITC", ranges), core.display8(r_raw, "TRITC", ranges)
    comp = core.composite(g8, r8)
    overlay, masks, n = comp.copy(), {}, {}
    for chan, img, color in (("FITC", g8, (255, 255, 255)), ("TRITC", r8, (255, 0, 255))):
        df, _ = particles_py.run(img, chan, min_size=S["min_size"])
        mask = particles_py.threshold_mask(img)[0]
        overlay[pipeline._outline(mask)] = color
        masks[chan], n[chan] = mask, len(df)
    return comp, overlay, masks["FITC"], masks["TRITC"], n["FITC"], n["TRITC"]


def tint(a8, rgb):
    return np.dstack([a8 * (c / 255) for c in rgb]).astype(np.uint8)


def as_recorded(a):
    """A raw channel shown from its lowest to its highest value, as a viewer opens it."""
    return core.to8(a, int(a.min()), int(a.max()))


def panel(ax, img, title, sub=None):
    ax.imshow(img, interpolation="lanczos")
    ax.set_xticks([]), ax.set_yticks([])
    for s in ax.spines.values():
        s.set_linewidth(0.8)
        s.set_color("#B0B0B0")
    ax.set_title(title, loc="left", fontsize=13, pad=8, color=INK)
    if sub:
        ax.text(0, -0.035, sub, transform=ax.transAxes, ha="left", va="top", fontsize=10.5, color=GREY, linespacing=1.35)


def arrow_between(fig, a, b):
    pa, pb = a.get_position(), b.get_position()
    y = (pa.y0 + pa.y1) / 2
    fig.patches.append(plt.matplotlib.patches.FancyArrowPatch(
        (pa.x1 + 0.004, y), (pb.x0 - 0.004, y), transform=fig.transFigure, arrowstyle="-|>",
        mutation_scale=14, lw=1.6, color=INK))


# ------------------------------------------------------------------ 1. processing steps
TURN = 90       # this made-up scan lies below its cut's center, so the app turns it 90 degrees counterclockwise


def processing_steps(g, r):
    g_scan, r_scan = np.rot90(g, -TURN // 90), np.rot90(r, -TURN // 90)    # as the microscope saved it
    g_turned, r_turned = core.rotate(g_scan, TURN), core.rotate(r_scan, TURN)
    comp, overlay, _, _, ng, nr = counted(g_turned, r_turned)
    lo_g, hi_g = pipeline.DEFAULTS["display"]["FITC"]
    lo_r, hi_r = pipeline.DEFAULTS["display"]["TRITC"]
    fig, axes = plt.subplots(1, 4, figsize=(16, 4.9), gridspec_kw={"wspace": 0.14})
    panel(axes[0], tint(as_recorded(g_scan), (0, 255, 0)), "1  Green (FITC), as recorded",
          "Raw 12-bit, as the scan was taken")
    panel(axes[1], tint(as_recorded(r_scan), (255, 0, 0)), "2  Red (TRITC), as recorded",
          "Raw 12-bit, as the scan was taken")
    panel(axes[2], comp, "3  Turned, display range set",
          f"Turned {TURN}° counterclockwise\nGreen {lo_g}–{hi_g}, red {lo_r}–{hi_r}")
    panel(axes[3], overlay, "4  Counted particles",
          f"Outlined: {ng} green (white)\nand {nr} red (magenta)")
    for a, b in zip(axes[:-1], axes[1:]):
        arrow_between(fig, a, b)
    for ax in axes[2:]:
        ax.text(0.02, 0.97, "center side", transform=ax.transAxes, ha="left", va="top", fontsize=9.5, color="white",
                bbox=dict(fc="black", ec="none", alpha=0.6, pad=1.5))
        ax.text(0.98, 0.97, "outer side", transform=ax.transAxes, ha="right", va="top", fontsize=9.5, color="white",
                bbox=dict(fc="black", ec="none", alpha=0.6, pad=1.5))
    save(fig, "processing-steps.png")


# ------------------------------------------------------------------ 2. orientation
def wall_square(ax, cx, cy, s, wall_side, fc="#F4F4F4", label=None, label_side="below"):
    """A scan as a square: the outer wall a thick dark band on one side, the tube-center side marked by a dot."""
    from matplotlib.patches import Rectangle
    ax.add_patch(Rectangle((cx - s / 2, cy - s / 2), s, s, fc=fc, ec=INK, lw=1.6, zorder=4))
    w = s * 0.14
    band = {"right": (cx + s / 2 - w, cy - s / 2, w, s), "left": (cx - s / 2, cy - s / 2, w, s),
            "top": (cx - s / 2, cy + s / 2 - w, s, w), "bottom": (cx - s / 2, cy - s / 2, s, w)}[wall_side]
    ax.add_patch(Rectangle(band[:2], band[2], band[3], fc=plots.DEAD_SHADES[0], ec="none", zorder=5))
    opp = {"right": (-1, 0), "left": (1, 0), "top": (0, -1), "bottom": (0, 1)}[wall_side]
    ax.plot(cx + opp[0] * s * 0.3, cy + opp[1] * s * 0.3, "o", ms=7, color=plots.LIVE_SHADES[0], zorder=6)
    if label:
        dy = -s / 2 - 0.1 if label_side == "below" else s / 2 + 0.1
        ax.text(cx, cy + dy, label, ha="center", va="top" if label_side == "below" else "bottom", fontsize=11.5,
                color=INK, zorder=7)


def orientation():
    from matplotlib.patches import FancyArrowPatch
    fig, ax = plt.subplots(figsize=(13, 5.6))
    ax.set_xlim(-3.3, 10.2), ax.set_ylim(-3.05, 2.85)
    ax.set_aspect("equal"), ax.axis("off")

    # left: four scans placed around a common center, with no sample outline
    R = 2.25
    ax.plot(0, 0, "+", ms=14, mew=2, color=INK, zorder=3)
    ax.text(0.12, -0.15, "center", fontsize=11, color=GREY, va="top", zorder=3)
    ax.text(0, R + 0.32, "Four scans around a center", ha="center", va="bottom", fontsize=13.5, color=INK)
    s, d = 0.9, R - 0.5
    scans = [("right", (d, 0), 0), ("bottom", (0, -d), 90), ("left", (-d, 0), 180), ("top", (0, d), 270)]
    for side, (x, y), _ in scans:
        ux, uy = (1 if x > 0 else -1 if x < 0 else 0), (1 if y > 0 else -1 if y < 0 else 0)
        ax.add_patch(FancyArrowPatch((ux * 0.35, uy * 0.35), (ux * (R + 0.2), uy * (R + 0.2)), arrowstyle="-|>",
                                     mutation_scale=12, lw=1, ls=(0, (3, 3)), color=GREY, zorder=1))
        wall_square(ax, x, y, s, side)

    # right: each scan turned so the center is on the left and the wall on the right
    ax.add_patch(FancyArrowPatch((2.95, 0), (4.05, 0), arrowstyle="-|>", mutation_scale=22, lw=2, color=INK))
    ax.text(3.5, 0.18, "turn", ha="center", va="bottom", fontsize=12, color=INK)
    ax.text(7.05, R + 0.32, "After turning", ha="center", va="bottom", fontsize=13.5, color=INK)
    cols = [4.85, 6.25, 7.65, 9.05]
    names = {"right": "Right scan", "bottom": "Bottom scan", "left": "Left scan", "top": "Top scan"}
    for (side, _, rot), x in zip(scans, cols):
        wall_square(ax, x, 0.85, s, side, fc="white")
        ax.text(x, 1.42, names[side], ha="center", va="bottom", fontsize=11.5, color=INK)
        ax.add_patch(FancyArrowPatch((x, 0.33), (x, -0.33), arrowstyle="-|>", mutation_scale=14, lw=1.5, color=GREY))
        ax.text(x + 0.1, 0, f"{rot}°" if rot else "0°", ha="left", va="center", fontsize=11, color=GREY)
        wall_square(ax, x, -0.85, s, "right")
    ax.text(7.05, -1.58, "Rotation counterclockwise, from where the scan sits around the center",
            ha="center", va="top", fontsize=11, color=GREY)
    ax.text(7.05, -2.05, "Every image: the side toward the center on the left",
            ha="center", va="top", fontsize=12.5, color=INK)
    # key
    ax.plot(4.25, -2.75, "o", ms=7, color=plots.LIVE_SHADES[0])
    ax.text(4.42, -2.75, "side toward the center", va="center", fontsize=10.5, color=GREY)
    ax.add_patch(plt.matplotlib.patches.Rectangle((7.05, -2.84), 0.12, 0.18, fc=plots.DEAD_SHADES[0], ec="none"))
    ax.text(7.3, -2.75, "side away from the center", va="center", fontsize=10.5, color=GREY)
    save(fig, "orientation.png", colors=64)


# ------------------------------------------------------------------ 3. live and dead
def live_dead(g, r):
    comp, _, gm, rm, _, _ = counted(g, r)
    # a crop around the colony with the most dead area beside live area, so all three kinds show
    from scipy import ndimage
    lab, k = ndimage.label(gm | rm, structure=np.ones((3, 3), bool))
    best, box = -1, None
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        part = lab[sl] == i
        live, dead = (part & gm[sl] & ~rm[sl]).sum(), (part & rm[sl]).sum()
        score = min(live, dead) * (1 if (part & gm[sl] & rm[sl]).sum() else 0)
        if score > best:
            best, box = score, sl
    cy, cx = (box[0].start + box[0].stop) // 2, (box[1].start + box[1].stop) // 2
    h = 96
    y0, x0 = int(np.clip(cy - h, 0, SIZE - 2 * h)), int(np.clip(cx - h, 0, SIZE - 2 * h))
    crop = (slice(y0, y0 + 2 * h), slice(x0, x0 + 2 * h))
    g8 = core.display8(g, "FITC")[crop]
    r8 = core.display8(r, "TRITC")[crop]
    gmc, rmc = gm[crop], rm[crop]
    cls = np.zeros(gmc.shape + (3,), np.uint8)
    cls[gmc & ~rmc] = (255, 255, 255)
    cls[rmc] = (255, 0, 255)
    big = lambda a: np.asarray(Image.fromarray(a).resize((a.shape[1] * 3, a.shape[0] * 3), Image.NEAREST))

    fig, axes = plt.subplots(1, 3, figsize=(13.5, 5.3), gridspec_kw={"wspace": 0.08})
    n_live, n_dead, n_both = int((gmc & ~rmc).sum()), int(rmc.sum()), int((gmc & rmc).sum())
    show = [(tint(g8, (0, 255, 0)), "Green: all bacteria", "Above the green threshold"),
            (tint(r8, (255, 0, 0)), "Red: dead cells", "Above the red threshold"),
            (cls, "Each pixel labelled",
             f"Live: green, no red ({n_live} px)\nDead: red, with or without green ({n_dead} px, {n_both} with green)")]
    for ax, (img, t, sub) in zip(axes, show):
        ax.imshow(big(img), interpolation="nearest")
        ax.set_xticks([]), ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_linewidth(0.8)
            sp.set_color("#B0B0B0")
        ax.set_title(t, loc="left", fontsize=13.5, pad=8, color=INK)
        ax.text(0, -0.03, sub, transform=ax.transAxes, ha="left", va="top", fontsize=11, color=GREY, linespacing=1.35)
    gl, rl = pipeline._outline(big((gmc * 255).astype(np.uint8)) > 0), pipeline._outline(big((rmc * 255).astype(np.uint8)) > 0)
    for ax, m in ((axes[0], gl), (axes[1], rl)):
        o = np.zeros(m.shape + (4,), np.uint8)
        o[m] = (255, 255, 255, 230)
        ax.imshow(o, interpolation="nearest")
    save(fig, "live-dead.png")


# ------------------------------------------------------------------ 4. plots
NAMES = {"A": "Control", "B": "Treated"}
UM = 0.86          # um per pixel of a made-up 20x capture, 1024 px wide
CAPTURE_PX = 1024


def summary_rows(rng, name, live, dead, n=4):
    files = [f"Captured {i}" for i in range(1, n + 1)]
    lv = np.clip(rng.normal(live, live * 0.18, n), 0.5, None)
    dd = np.clip(rng.normal(dead, dead * 0.25, n), 0.05, None)
    return pd.DataFrame({"folder": name, "file": files, "use": True,
                         "green_count": rng.poisson(lv * 6).astype(int), "red_count": rng.poisson(dd * 9).astype(int),
                         "live_density_pct": lv.round(3), "dead_density_pct": dd.round(3),
                         "dead_fraction_pct": (100 * dd / (lv + dd)).round(3),
                         "width_px": CAPTURE_PX, "um_per_px": UM, "display_adjusted": False})


def write_folder(root, name, s, profile, rng):
    d = os.path.join(root, name)
    os.makedirs(os.path.join(d, "particles"))
    s.to_csv(os.path.join(d, "summary.csv"), index=False)
    bands, rows = 16, []
    edges = np.linspace(0, CAPTURE_PX, bands + 1).astype(int)
    for f, lv, dd in zip(s["file"], s["live_density_pct"], s["dead_density_pct"]):
        live_w, dead_w = profile
        for b in range(bands):
            t = (b + 0.5) / bands
            px = (edges[b + 1] - edges[b]) * CAPTURE_PX
            rows.append(dict(file=f, use=True, band=b, x0_px=int(edges[b]), x1_px=int(edges[b + 1]), band_px=int(px),
                             live_px=int(px * lv / 100 * live_w(t) * rng.uniform(0.85, 1.15)),
                             dead_px=int(px * dd / 100 * dead_w(t) * rng.uniform(0.8, 1.2))))
        for color, k, scale in (("green", int(lv * 2.5), 1.0), ("red", int(dd * 4), 0.45)):
            w = live_w if color == "green" else dead_w
            x = []
            while len(x) < k:              # positions drawn in proportion to the profile
                c = rng.uniform(0, 1)
                if rng.uniform(0, 2.2) < w(c):
                    x.append(c * CAPTURE_PX)
            area = np.clip(rng.lognormal(np.log(60 * scale), 0.9, k) * (1.4 - 0.6 * np.array(x) / CAPTURE_PX), 1, 4000)
            pd.DataFrame({"Area": area.round().astype(int), "X": np.round(x, 1),
                          "Y": rng.uniform(0, CAPTURE_PX, k).round(1)}).to_csv(
                os.path.join(d, "particles", f"{f}_{color}.csv"), index=False)
    pd.DataFrame(rows).to_csv(os.path.join(d, "area_profile.csv"), index=False)
    with open(os.path.join(d, "run_info.json"), "w") as fh:
        json.dump({"settings": pipeline.settings_with_defaults({"layout": "tube"}), "file_names": 2}, fh)


# live and dead area across the image, from the tube center (t = 0) to the outer wall (t = 1), relative to the mean
SHAPES = {"A": (lambda t: 1.15 - 0.3 * t, lambda t: 0.8 + 0.4 * t),
          "B": (lambda t: 1.35 - 0.7 * t, lambda t: 0.35 + 1.3 * t ** 1.4)}
LEVELS = {"A": (11.0, 0.9), "B": (6.5, 2.6)}        # mean live and dead area, % of the image


def conditions_root(root, rng):
    """Control (A) and Treated (B), three samples each, at two positions, four captures per folder."""
    for c in "AB":
        for sample in (1, 2, 3):
            ls, ds = rng.normal(1, 0.15), rng.normal(1, 0.2)
            for pos in (1, 2):
                live, dead = LEVELS[c]
                write_folder(root, f"{c}{sample}_P{pos}", summary_rows(rng, f"{c}{sample}_P{pos}", live * ls, dead * ds),
                             SHAPES[c], rng)


def days_root(root, rng):
    """A shared day 0, then Control and Treated on days 3, 7 and 14, three samples each."""
    for sample in (1, 2, 3):
        write_folder(root, f"D0_r{sample}", summary_rows(rng, f"D0_r{sample}", 4.0, 0.5), SHAPES["A"], rng)
    grow = {"A": {3: (8.0, 0.7), 7: (12.5, 1.0), 14: (15.0, 1.6)},
            "B": {3: (5.0, 1.6), 7: (5.8, 2.9), 14: (6.2, 4.1)}}
    for c, by_day in grow.items():
        for day, (live, dead) in by_day.items():
            for sample in (1, 2, 3):
                n = f"{c}_D{day}_r{sample}"
                write_folder(root, n, summary_rows(rng, n, live, dead), SHAPES[c], rng)


def plot(root, name, width=WIDTH_PX, **p):
    plt.close("all")
    with plots._lock, plots.rc(p):
        fig, _, _ = plots.make(root, p, fig_settings={"names": NAMES})
    save(fig, name, width)


def app_plots():
    rng = np.random.default_rng(3)
    with tempfile.TemporaryDirectory() as tmp:
        cond, days = os.path.join(tmp, "conditions"), os.path.join(tmp, "days")
        os.makedirs(cond), os.makedirs(days)
        conditions_root(cond, rng)
        days_root(days, rng)
        plot(cond, "plot-conditions.png", kind="compare", measures="area", unit="sample", style="dots")
        plot(cond, "plot-profile.png", kind="profile", bands=8, units="um", unit="sample", group="channel")
        plot(days, "plot-days.png", kind="days", measures="area", dstyle="lines", width=2000)
        plot(cond, "plot-scatter.png", kind="scatter", by="condition", units="um")


if __name__ == "__main__":
    g, r = colonies_image()
    processing_steps(g, r)
    orientation()
    live_dead(g, r)
    app_plots()
