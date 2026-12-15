"""Which scan is which side of the tube, and how far each one is turned."""
import os
from datetime import datetime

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
