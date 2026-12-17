"""What matters on someone else's computer: which images still count as checked, another program on the port, a
full disk, names in a problem report, and scans with other spellings."""
import json
import os
import shutil
import subprocess
import sys
import threading
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pandas as pd
import pytest

from cellpipe import core, pipeline, report, updates
from conftest import ROOT

LOOK = {"FITC": [300, 2500], "TRITC": [1000, 3100]}


def looked_at(app, *files):
    for f in files:
        app.post("/api/seen", folder="A3_P1", file=f)
    assert app.post("/api/check", folder="A3_P1", step="images", on=True)["checks"]["images"]


def names(app):
    return [r["file"] for r in app.get("/api/folder/A3_P1")["summary"]]


def again(app):
    app.post("/api/process", folders=["A3_P1"])
    app.wait()


# ---------- checked and looked at

def test_a_new_brightness_takes_the_check_back(app):
    a, b, c = names(app)[:3]
    looked_at(app, a, b)
    d = app.post("/api/adjust", folder="A3_P1", file=a, ranges=LOOK)
    assert not d["checks"]["images"] and d["recheck"] == 1
    assert set(d["seen"]) == {a, b}                 # a is on the screen
    d = app.post("/api/check", folder="A3_P1", step="images", on=True)
    assert d["checks"]["images"] and not d["recheck"]
    app.post("/api/adjust", folder="A3_P1", file=b, ranges=LOOK)
    assert app.post("/api/adjust", folder="A3_P1", file=c, ranges=LOOK)["recheck"] == 2


def test_the_same_brightness_changes_nothing(app):
    a = names(app)[0]
    looked_at(app, a)
    S = app.get("/api/state")["settings"]["display"]
    d = app.post("/api/adjust", folder="A3_P1", file=a, ranges=S)
    assert d["checks"]["images"] and d["seen"] == [a]


def test_used_for_all_the_others_have_to_be_looked_at_again(app):
    a, b = names(app)[:2]
    looked_at(app, a, b)
    d = app.post("/api/adjust", folder="A3_P1", file=a, ranges=LOOK, all=True)
    assert d["seen"] == [a] and d["recheck"] == 8 and not d["checks"]["images"]


def test_processing_again_keeps_the_marks_of_what_stayed_the_same(app):
    a, b, c = names(app)[:3]
    looked_at(app, a, b, c)
    f = os.path.join(app.out, "cellpipe_adjustments.json")
    adj = json.load(open(f)) if os.path.exists(f) else {}
    json.dump({**adj, "A3_P1": {b: LOOK}}, open(f, "w"))        # only b is different the next time
    again(app)
    d = app.folder()
    assert set(d["seen"]) == {a, c} and d["recheck"] == 1 and not d["checks"]["images"]


def test_processing_again_with_the_same_result_keeps_everything(app):
    a, b = names(app)[:2]
    looked_at(app, a, b)
    again(app)
    d = app.folder()
    assert d["checks"]["images"] and set(d["seen"]) == {a, b} and d["recheck"] == 0


# ---------- the port

def start(tmp_path, port, config="config.json"):
    code = f"import app; app.PORT = {port}; s, p = app.open_port(); print(bool(s), p)"
    env = {k: v for k, v in os.environ.items() if k != "CELLPIPE_PORT"}
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60,
                       env={**env, "CELLPIPE_CONFIG": str(tmp_path / config)})
    return r.stdout.split() or r.stderr


@pytest.fixture
def serve():
    open_ = []

    def go(reply):
        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                body = reply.encode()
                self.send_response(200 if reply else 404)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        s = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        open_.append(s)
        return s.server_port
    yield go
    for s in open_:
        s.shutdown()
        s.server_close()


def test_another_program_on_the_port(serve, tmp_path):
    for reply in ("", "hello", '{"app": "thb-confocal-process", "copy": "someone else"}'):
        port = serve(reply)
        ok, got = start(tmp_path, port)
        assert ok == "True" and int(got) > port


def test_the_same_copy_is_opened_not_started_twice(serve, tmp_path):
    r = subprocess.run([sys.executable, "-c", "import app, json; print(json.dumps(app.who()))"], cwd=ROOT, capture_output=True,
                       text=True, env={**os.environ, "CELLPIPE_CONFIG": str(tmp_path / "config.json")})
    port = serve(r.stdout.strip())
    assert start(tmp_path, port) == ["False", str(port)]
    assert start(tmp_path, port, "other.json")[0] == "True"


# ---------- a full disk

def test_stops_before_a_folder_that_does_not_fit(app, tmp_path):
    code = f"""
import shutil, app
app.config.update(input={app.scans!r}, output={app.out!r})
shutil.disk_usage = lambda p: shutil._ntuple_diskusage(10**12, 10**12, 5 * 10**6)
app.job.update(queue=["A3_P1", "A3_P1"], total=2, running=True)
app.run_job()
print(app.job["problem"], app.job["queue"], app.job["errors"], app.job["running"])
"""
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60,
                       env={**os.environ, "CELLPIPE_CONFIG": str(tmp_path / "none.json")})
    assert "almost full" in r.stdout and r.stdout.strip().endswith("[] {} False"), r.stdout + r.stderr


# ---------- the problem report

def test_names_of_scans_stay_out_of_a_report():
    text = report.clean("Captured 3 and KO_drugX_2 in KO_P1 failed", {"KO_drugX_2": "(scan)", "KO_P1": "(folder)"})
    assert text == "Captured 3 and (scan) in (folder) failed"


def test_the_open_folder_in_a_report(app):
    f = os.path.join(app.scans, "A3_P1")
    old = sorted(n for n in os.listdir(f) if n.endswith(".nd2"))[0]
    os.rename(os.path.join(f, old), os.path.join(f, "secret drug.nd2"))
    text = app.post("/api/report", page={}, problems=["secret drug can't be read"], steps=[], folder="A3_P1")["text"]
    assert "secret" not in text and "scan " in text


# ---------- spellings

def test_capital_endings_and_accents(tmp_path):
    (tmp_path / "a.ND2").write_bytes(b"")
    (tmp_path / "b.nd2").write_bytes(b"")
    (tmp_path / "c.tif").write_bytes(b"")
    assert len(core.matching(str(tmp_path), core.ND2)) == 2
    assert core.same(unicodedata.normalize("NFD", "Zélie_P1")) == core.same(unicodedata.normalize("NFC", "Zélie_P1"))


def test_accents_in_the_summary(app):
    nfd, nfc = (unicodedata.normalize(k, "Zélie_P1") for k in ("NFD", "NFC"))
    shutil.copytree(os.path.join(app.out, "A3_P1"), os.path.join(app.out, nfd))
    pipeline.write_experiment_summary(app.out, {nfc})
    assert len(pd.read_csv(os.path.join(app.out, "experiment_summary.csv"))) == 8


# ---------- which version

def test_the_methods_text_has_the_version_of_the_app(app):
    info = json.load(open(os.path.join(app.out, "A3_P1", "run_info.json")))
    assert info["versions"]["app"] == updates.VERSION
    text = app.get("/api/methods")
    assert f"version {updates.VERSION}" in json.dumps(text)


def test_nothing_comes_from_the_internet():
    for f in ("index.html", "style.css", "topbar.css"):
        s = open(os.path.join(ROOT, "web", f)).read()
        assert "http://" not in s.replace("http://www.w3.org", "") and "https://" not in s
    assert os.path.getsize(os.path.join(ROOT, "web", "fonts", "geist-latin.woff2")) > 10000


def test_oldest_macs():
    sys.path.insert(0, ROOT)
    import release
    release.check_macs()


# ---------- past scans

def test_show_in_finder_from_past_scans_opens_only_folders_on_the_list(app, tmp_path):
    """The page may ask for a remembered scans or results folder only: never any other folder on the computer."""
    for f in ("/", os.path.expanduser("~"), str(tmp_path)):
        status, reply = app.call("/api/reveal", {"past": f})
        assert status == 404, reply
