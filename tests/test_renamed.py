"""The app was called THB Confocal Process before 1.6.2: copies and folders of that name keep working."""
import importlib
import os
import sys

from cellpipe import thumbs, updates


def test_installed_copies_update_from_the_old_address_and_file():
    # copies from before 1.6.2 ask this address for this file; GitHub forwards the old address to the renamed one,
    # and release.py puts the file of the old name in every release (tests/test_release.py checks it is the same)
    import release
    assert release.OLD_NAME + ".zip" == "thb-confocal-process.zip" and updates.ZIP == release.NAME + ".zip"
    assert updates.URL.endswith("/enpuyou/microscopy-image-processing/releases/latest/download") or os.environ.get("CELLPIPE_UPDATE_URL")


def test_the_old_cache_is_moved_once_and_kept_if_the_new_one_is_there(tmp_path, monkeypatch):
    monkeypatch.delenv("CELLPIPE_CACHE", raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))        # Windows' home
    old = tmp_path / "Library" / "Caches" / "THB Confocal Process" / "thumbs" / "x"
    old.mkdir(parents=True)
    (old / "a.jpg").write_bytes(b"1")
    new = tmp_path / "Library" / "Caches" / "Microscopy Image Processing" / "thumbs"
    assert thumbs.root() == str(new)
    assert (new / "x" / "a.jpg").read_bytes() == b"1" and not old.exists()
    old.mkdir(parents=True)                                  # the new one is there: the old one is left alone
    assert thumbs.root() == str(new) and old.exists()


def test_results_go_to_the_old_folder_while_it_is_there(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))        # Windows' home
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import app
    docs = tmp_path / "Documents"
    assert app._results_home() == str(docs / "Microscopy Image Processing results")
    (docs / "THB Confocal Process results").mkdir(parents=True)
    assert app._results_home() == str(docs / "THB Confocal Process results")      # never split over two folders
