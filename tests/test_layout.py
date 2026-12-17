"""Which scan is which side of the tube, and how far each one is turned."""
import math
import os
from datetime import datetime, timedelta

import numpy as np
import pytest
from PIL import Image

from cellpipe import core, pipeline
from conftest import MANUAL, need


def cut(x, y, r=3000, prefix=""):
    """4 scans around a center: right, top, left, bottom in stage coordinates."""
    return {f"{prefix}right": (x + r, y), f"{prefix}top": (x, y + r),
            f"{prefix}left": (x - r, y), f"{prefix}bottom": (x, y - r)}


def test_rotation_for_each_side():
    ori, warnings = core.orientations(cut(0, 0))
    assert {n: o["rot"] for n, o in ori.items()} == {"right": 180, "top": 90, "left": 0, "bottom": 270}
    assert warnings == []


def test_two_cuts_are_separated():
    ori, warnings = core.orientations({**cut(0, 0, prefix="a_"), **cut(30000, 0, prefix="b_")})
    assert {o["cut"] for n, o in ori.items() if n.startswith("a_")} == {0}
    assert {o["cut"] for n, o in ori.items() if n.startswith("b_")} == {1}
    assert warnings == []


def test_newest_retake_is_used():
    pos = {**cut(0, 0), "again": (3100, 50)}
    ori, _ = core.orientations(pos, {"right": datetime(2026, 1, 1), "again": datetime(2026, 1, 2)})
    assert ori["again"]["use"] and not ori["right"]["use"]
    assert ori["right"]["retake_of"] == "again"
    assert ori["right"]["rot"] == ori["again"]["rot"] == 180


def test_missing_scan_is_flagged():
    pos = cut(0, 0)
    del pos["top"]
    assert any("not a multiple of 4" in w for w in core.orientations(pos)[1])


def test_rotate_is_counterclockwise():
    a = np.array([[1, 2], [3, 4]])
    assert core.rotate(a, 90).tolist() == [[2, 4], [1, 3]]


def test_matches_the_labs_manual_rotations():
    """All 8 scans of A2_P1 are turned the way they were turned by hand."""
    need(MANUAL)
    small = lambda a: np.asarray(Image.fromarray(a).resize((128, 128)), dtype=float).ravel()
    ori, warnings, n = pipeline.check_layout(MANUAL)
    assert n == 8 and warnings == []
    for name, o in ori.items():
        by_hand = small(np.asarray(Image.open(os.path.join(MANUAL, name + ".png")).convert("L")))
        green = core.display8(core.load(os.path.join(MANUAL, name + ".nd2"))[0]["FITC"], "FITC")
        match = {r: np.corrcoef(small(core.rotate(green, r)), by_hand)[0, 1] for r in (0, 90, 180, 270)}
        assert max(match, key=match.get) == o["rot"], name
        assert match[o["rot"]] > 0.9, name


# ---------- cuts that going by place gets wrong (real stage positions)

P1 = {"Captured": (-12353, 31977), "Captured 1": (-12448, 35598), "Captured 2": (-14247, 33821), "Captured 3": (-11161, 33640),
      "Captured 4": (-15153, 27655), "Captured 6": (-16741, 26018), "Captured 7": (-14786, 24119), "Captured 8": (-13216, 25896)}
STRAY = {"Captured 5": (-33190, 22865)}        # the missing side of P2's second cut
P3 = {"Captured 1": (-51031, 25289), "Captured 2": (-52748, 27008), "Captured 3": (-50889, 28425), "Captured 4": (-49593, 26666),
      "Captured 8": (-51087, 25747), "Captured 7": (-52746, 23791), "Captured 6": (-52664, 27246), "Captured 5": (-54642, 25449)}
IN_ORDER = {n: datetime(2026, 1, 1, 10, i) for i, n in enumerate(P3)}


def rots(ori):
    return {n: o["rot"] for n, o in ori.items()}


def test_two_cuts_lying_over_each_other():
    """Scans of the second cut are 0.3 and 0.5 mm from scans of the first: not retakes, but other sides."""
    ori, warnings = core.orientations(P3, IN_ORDER)
    assert warnings == [] and all(o["use"] for o in ori.values())
    assert rots(ori) == {"Captured 1": 270, "Captured 2": 0, "Captured 3": 90, "Captured 4": 180,
                         "Captured 8": 180, "Captured 7": 270, "Captured 6": 90, "Captured 5": 0}
    assert len({ori[n]["cut"] for n in ("Captured 1", "Captured 2", "Captured 3", "Captured 4")}) == 1


def test_a_retake_among_cuts_lying_over_each_other():
    pos = {**P3, "again": (-54600, 25500)}
    ori, warnings = core.orientations(pos, {**IN_ORDER, "again": datetime(2026, 1, 1, 11)})
    assert ori["Captured 5"]["retake_of"] == "again" and not ori["Captured 5"]["use"] and ori["again"]["rot"] == ori["Captured 5"]["rot"] == 0
    assert sum(o["use"] for o in ori.values()) == 8 and warnings == ["retakes at one spot: Captured 5, again -> using again"]


def test_one_scan_far_away_does_not_disturb_the_others():
    alone = rots(core.orientations(P1)[0])
    ori, warnings = core.orientations({**P1, **STRAY})
    assert {n: r for n, r in rots(ori).items() if n not in STRAY} == alone
    assert alone == {"Captured": 270, "Captured 1": 90, "Captured 2": 0, "Captured 3": 180,
                     "Captured 4": 90, "Captured 6": 0, "Captured 7": 270, "Captured 8": 180}
    assert len(warnings) == 1 and warnings[0].startswith("Captured 5: 17 mm from the other scans")
    assert "no cut to turn it by" in ori["Captured 5"]["flags"]


def test_a_cut_with_a_missing_scan_is_still_one_cut():
    three = {n: p for n, p in P1.items() if n != "Captured 7"}
    ori, warnings = core.orientations(three)
    assert rots(ori)["Captured 4"] == 90 and rots(ori)["Captured 6"] == 0 and rots(ori)["Captured 8"] == 180
    assert any("has 3 scans, expected 4" in w for w in warnings)


def _two_cuts(apart, seed):
    """Two cuts of 4 scans, each taken in one go, with their centers `apart` um from each other."""
    import random
    r, pos, times = random.Random(seed), {}, {}
    way = r.uniform(0, 2 * math.pi)
    for cut in (0, 1):
        for side in r.sample(range(4), 4):
            a, far = math.radians(90 * side + r.gauss(0, 5)), 1620 * r.gauss(1, .07)
            times[f"{cut}_{side}"] = datetime(2026, 1, 1) + timedelta(minutes=2 * len(pos))
            pos[f"{cut}_{side}"] = (cut * apart * math.cos(way) + far * math.cos(a), cut * apart * math.sin(way) + far * math.sin(a))
    return pos, times


@pytest.mark.parametrize("apart", [0, 500, 1000, 1500, 2000, 3000, 5000])
def test_two_cuts_at_any_distance_are_told_apart(apart):
    for seed in range(15):
        pos, times = _two_cuts(apart, seed)
        out, warnings = core.orientations(pos, times)
        assert all(o["use"] and o["rot"] == (180 - 90 * int(n[2])) % 360 for n, o in out.items()), (seed, warnings)
        assert all(len({out[f"{c}_{s}"]["cut"] for s in range(4)}) == 1 for c in (0, 1))
        assert apart or "lie on each other" in warnings[0]


def test_close_cuts_without_times_are_never_silently_guessed_as_one():
    pos, _ = _two_cuts(2000, 3)
    assert any("no times" in w or "cut" in w for w in core.orientations(pos, {n: None for n in pos})[1])
