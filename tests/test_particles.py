"""Thresholding and counting."""
import numpy as np

from cellpipe import particles_py


def test_counts_and_measures_spots():
    mask = np.zeros((60, 60), bool)
    mask[5:15, 5:15] = True       # 100 px
    mask[30:34, 40:45] = True     # 20 px
    mask[50, 50] = True           # 1 px
    df = particles_py.analyze_particles(mask, "x", min_size=1)
    assert sorted(df["Area"]) == [1, 20, 100]
    assert len(particles_py.analyze_particles(mask, "x", min_size=10)) == 2


def test_diagonal_pixels_are_one_particle():
    mask = np.zeros((10, 10), bool)
    mask[3, 3] = mask[4, 4] = True
    assert len(particles_py.analyze_particles(mask, "x", min_size=1)) == 1


def test_threshold_finds_bright_spots():
    rng = np.random.default_rng(0)
    img = rng.integers(0, 20, (100, 100)).astype(np.uint8)
    img[40:60, 40:60] = 200
    mask, level = particles_py.threshold_mask(img)
    assert mask[40:60, 40:60].all() and mask.sum() == 400
    assert 19 < level <= 200


def test_image_without_signal_has_no_particles():
    """ImageJ's threshold would select every pixel of a black image."""
    df, level = particles_py.run(np.zeros((50, 50), np.uint8), "x", min_size=1)
    assert len(df) == 0 and np.isnan(level)
