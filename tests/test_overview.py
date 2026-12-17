"""The overview of a sample: where the scans lie on it, and its pictures. No scans needed."""
import io
import os

import numpy as np
import pytest
from PIL import Image

from cellpipe import core, overview, survey

LARGE = dict(kind="large", channels=["FITC", "TD"], x=-13000, y=-9000, width=7000, height=5000, um=1.7)      # 11.9 x 8.5 mm


def scan(x=-13000, y=-9000, **kw):
    return {**dict(kind="image", channels=["FITC", "TD"], x=x, y=y, width=1024, height=1024, um=0.859), **kw}


def test_a_scan_at_the_position_of_the_overview_is_in_its_middle():
    p = overview.place(scan(), LARGE)
    assert (p["x"], p["y"], p["out"]) == (5.95, 4.25, 0) and p["w"] == p["h"] == pytest.approx(0.88, abs=0.001)


def test_stage_x_is_mirrored_and_stage_y_is_not():
    """As in the diagram of the tube cuts: further along x is further left, further along y is further down."""
    assert overview.place(scan(x=-12000), LARGE)["x"] == pytest.approx(4.95)
    assert overview.place(scan(y=-8000), LARGE)["y"] == pytest.approx(5.25)


def test_a_known_folder():
    """Captured 1 of FI_D6_r1: matched by eye and by its brightfield at 8.1, 3.9 mm."""
    over = dict(LARGE, x=-13057.3, y=-9070.4, width=6978, height=4926, um=1.71)
    p = overview.place(scan(x=-15226.5, y=-9395.0), over)
    assert (p["x"], p["y"]) == (pytest.approx(8.14, abs=0.1), pytest.approx(3.90, abs=0.1))


def test_scans_outside_the_overview_are_told_apart():
    left = -13000 + 5950        # the stage position of the left edge
    out = lambda dx: overview.place(scan(x=left + dx), LARGE)["out"]
    assert [out(-1000), out(-380), out(-200), out(0), out(1000)] == [0, 0, 1, 1, 2]


@pytest.fixture
def folder(monkeypatch):
    def go(files, **kw):
        monkeypatch.setattr(survey, "files", lambda p: files)
        return overview.find("x", **kw)
    return go


def test_a_folder_without_an_overview(folder):
    assert folder({"Captured": scan(), "ND Acquisition": scan(kind="stack")}) == []


def test_the_overview_with_the_most_images_comes_first(folder):
    far = dict(LARGE, x=50000)
    got = folder({"Large Image": far, "Large Image 1": LARGE, "Captured": scan(), "ND Acquisition": scan(kind="stack"),
                  "broken": dict(kind="unreadable", error="")})
    assert [o["file"] for o in got] == ["Large Image 1", "Large Image"]
    assert [(p["file"], p["stack"], p["out"]) for p in got[0]["places"]] == [("Captured", False, 0), ("ND Acquisition", True, 0)]


def test_files_left_out_are_not_on_it(folder):
    fs = {"Large Image": LARGE, "Captured": scan(), "Captured 1": scan()}
    assert [p["file"] for p in folder(fs, ignore=["Captured 1"])[0]["places"]] == ["Captured"]
    assert folder(fs, ignore=["Large Image"]) == []


RNG = np.random.default_rng(0)


def gel(spots=True):
    """A glowing gel in the right half, darker around it, with one large and one small stained spot in it."""
    a = RNG.normal(100, 15, (1000, 1400))
    a[:, 700:] += 400 + RNG.normal(0, 30, (1000, 700))
    if spots:
        a[480:520, 980:1020] += 900
        a[200:206, 1200:1206] += 900
    return a.clip(0, 4095).astype(np.uint16)


def test_stain_shows_colonies_and_not_the_glow_of_the_gel():
    s = overview.stain(gel(), 1.7)
    assert s[485:515, 985:1015].min() > 0.5 and s[202:204, 1202:1204].min() > 0.5
    s[470:530, 970:1030] = s[195:211, 1195:1211] = 0
    s[:, 700:730] = 0       # a perfectly sharp gel edge shows as a thin line
    assert (s > 0.2).mean() < 0.001
    empty = overview.stain(gel(False), 1.7)
    empty[:, 700:730] = 0
    assert (empty > 0.2).mean() < 0.001
    assert not overview.stain(np.zeros((300, 300), np.uint16), 1.7).any()


@pytest.mark.parametrize("channels, kinds", [(["FITC", "TD"], {"plain", "color"}), (["TD"], {"plain"}), (["FITC"], {"color"})])
def test_pictures(monkeypatch, channels, kinds):
    ch = {c: gel() if c == "FITC" else np.full((1000, 1400), 900, np.uint16) for c in channels}
    monkeypatch.setattr(core, "load", lambda p: (ch, (0, 0), 1.7, None, 12))
    got = overview.pictures("x", wide=350)
    assert set(got) == kinds
    for b in got.values():
        assert Image.open(io.BytesIO(b)).size == (350, 250)
    if "color" in got:
        a = np.asarray(Image.open(io.BytesIO(got["color"])), int)
        assert a[125, 250, 1] > a[125, 250, 0] + 80


def test_the_app_keeps_the_pictures_and_only_serves_overviews(monkeypatch, tmp_path):
    import app
    src = tmp_path / "scans" / "F1"
    os.makedirs(src)
    for n in ("Large Image", "Captured"):
        (src / f"{n}.nd2").write_bytes(b"x")
    monkeypatch.setattr(survey, "files", lambda p: {"Large Image": LARGE, "Captured": scan()})
    monkeypatch.setattr(survey, "read", lambda p: LARGE if "Large" in p else scan())
    monkeypatch.setattr(app, "has_red", lambda: False)
    made = []
    monkeypatch.setattr(overview, "pictures", lambda p, c: made.append(c) or {"plain": b"p", "color": b"c"})
    monkeypatch.setitem(app.config, "output", str(tmp_path / "results"))
    monkeypatch.setattr(app, "map_cache", {})
    os.makedirs(tmp_path / "results")
    get = lambda f="Large Image", k="color": app.map_picture(str(src), f, k)
    assert get() == b"c" and get(k="plain") == b"p" and made == [("FITC",)]
    assert os.listdir(tmp_path / "results") == []              # an unused results folder stays empty
    assert get("Captured") is None and get("../Large Image") is None
    os.makedirs(tmp_path / "results" / app.WORK)
    app.map_cache.clear()
    get(), app.map_cache.clear()
    assert get() == b"c" and len(made) == 2                    # the third time from the disk
