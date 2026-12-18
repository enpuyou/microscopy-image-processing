"""Shared test setup. Nothing here touches your own results or app settings: everything runs on
copies in a temporary folder, with its own config file and port.

Tests that need real scans use sample_image/ (not in the repository) and are skipped without it.
"""
import glob
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
SCAN = os.path.join(ROOT, "sample_image", "origin_scan", "A3_P1")
MANUAL = os.path.join(ROOT, "sample_image", "processed", "A2_P1")
# small copies of pictures go to the app's cache: in tests, never the one on this computer
os.environ.setdefault("CELLPIPE_CACHE", tempfile.mkdtemp(prefix="cellpipe-cache-"))
# the app in Applications and its log (cellpipe/launcher.py): in tests, never in the real home folder
os.environ.setdefault("CELLPIPE_MAC_HOME", tempfile.mkdtemp(prefix="cellpipe-home-"))


def pytest_addoption(parser):
    parser.addoption("--quick", action="store_true", help="only tests that start no app and process no scans, and those marked smoke")
    parser.addoption("--safari", action="store_true", help="also open the pages in Safari's engine (Mac only)")
    parser.addoption("--release", action="store_true", help="also the long end-to-end tests marked release (tests/run.py release)")


def pytest_configure(config):
    config.addinivalue_line("markers", "smoke: part of --quick although it starts the app")
    config.addinivalue_line("markers", "slow: left out of --quick although it needs no app (takes many seconds)")
    config.addinivalue_line("markers", "release: a long end-to-end test, run only with --release (tests/run.py release)")


def pytest_collection_modifyitems(config, items):
    out = [] if config.getoption("--release") else [i for i in items if i.get_closest_marker("release")]
    if config.getoption("--quick"):
        slow = {"processed", "green_done"}
        out += [i for i in items if (slow & set(i.fixturenames) and not i.get_closest_marker("smoke") or i.get_closest_marker("slow"))
                and i not in out]
    if out:
        config.hook.pytest_deselected(items=out)
        items[:] = [i for i in items if i not in out]


def need(path):
    if not glob.glob(os.path.join(path, "Captured*.nd2")):
        pytest.skip("needs the sample scans in sample_image/")


class App:
    """The real app, running on a test copy."""

    def __init__(self, folder, chosen=True):
        """chosen=False: no folders chosen yet, as on the first start."""
        self.dir = str(folder)
        self.scans, self.out = os.path.join(self.dir, "scans"), os.path.join(self.dir, "results")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        cfg = os.path.join(self.dir, "config.json")
        with open(cfg, "w") as fh:
            json.dump({"input": self.scans if chosen else "", "output": self.out if chosen else "", "recent": []}, fh)
        self.log = open(os.path.join(self.dir, "server.log"), "w")
        self.proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "app.py"), "--no-browser"], cwd=ROOT,
                                     env={**os.environ, "CELLPIPE_CONFIG": cfg, "CELLPIPE_PORT": str(self.port),
                                          "CELLPIPE_UPDATE_URL": "http://127.0.0.1:9",
                                          "CELLPIPE_RESULTS_HOME": os.path.join(self.dir, "home"),
                                          "CELLPIPE_CACHE": os.path.join(self.dir, "cache")},
                                     stdout=self.log, stderr=self.log)
        for _ in range(600):
            try:
                self.get("/api/state")
                return
            except OSError:
                time.sleep(0.05)
        self.stop()
        raise RuntimeError("the app didn't start: " + open(self.log.name).read()[-2000:])

    def stop(self):
        self.proc.terminate()
        self.proc.wait(10)
        self.log.close()

    def call(self, path, body=None, **headers):
        """(status, reply)"""
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data,
                                     headers={"Content-Type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def get(self, path, **query):
        status, reply = self.call(path + ("?" + urllib.parse.urlencode(query) if query else ""))
        assert status == 200, reply
        return reply

    def post(self, path, **body):
        status, reply = self.call(path, body)
        assert status == 200, reply
        return reply

    def wait(self):
        """Until processing has finished, without errors."""
        for _ in range(3000):
            job = self.get("/api/state")["job"]
            if not job["running"]:
                break
            time.sleep(0.1)
        assert not job["running"] and not job.get("errors"), job

    def folder(self, name="A3_P1"):
        return next(f for f in self.get("/api/folders") if f["name"] == name)

    def plot(self, **opts):
        return self.get("/api/plot", p=json.dumps(opts))


@pytest.fixture(scope="session")
def processed(tmp_path_factory):
    """One sample folder, processed and saved once through the app: {scans/, results/}."""
    need(SCAN)
    shared = os.environ.get("CELLPIPE_TEST_SHARED")     # set by run.py: several pytests at once make it only once
    if not shared:
        return process_sample(tmp_path_factory.mktemp("processed"))
    import fcntl
    d = Path(shared) / "processed"
    with open(os.path.join(shared, "lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)                # the others wait here until it is complete
        if not d.exists():
            made = Path(tempfile.mkdtemp(dir=shared))
            process_sample(made)
            os.rename(made, d)
    return d


def copy_scans(d):
    """d/scans/A3_P1: the sample folder, as it comes from the microscope."""
    os.makedirs(d / "scans" / "A3_P1")
    for f in glob.glob(os.path.join(SCAN, "Captured*.nd2")):
        shutil.copy2(f, d / "scans" / "A3_P1")
    for f in glob.glob(os.path.join(SCAN, "ND*.nd2")):      # 360 MB: linked, not copied
        os.symlink(f, d / "scans" / "A3_P1" / os.path.basename(f))


def process_sample(d):
    copy_scans(d)
    os.makedirs(d / "results")
    app = App(d)
    try:
        assert app.folder()["status"] == "new"
        app.post("/api/process", folders=["A3_P1"])
        app.wait()
        assert app.folder()["saved"] == "none"      # processing alone must not touch the saved results
        assert app.post("/api/save", folders=["A3_P1"])["saved"] == ["A3_P1"]
    finally:
        app.stop()
    return d


@pytest.fixture
def app(processed, tmp_path):
    """The app on a fresh copy of the processed folder, so tests can't affect each other."""
    for d in ("scans", "results"):
        shutil.copytree(processed / d, tmp_path / d, symlinks=True)
    a = App(tmp_path)
    yield a
    a.stop()
