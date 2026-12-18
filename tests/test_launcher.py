"""The app in Applications (cellpipe/launcher.py) and Quit. Everything in a temporary home folder: nothing is put in the real
Applications, no message is shown and no page opens (osascript, uv and the browser are stand-ins that note what they got)."""
import json
import os
import plistlib
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from conftest import ROOT, App

from cellpipe import launcher

mac_only = pytest.mark.skipif(sys.platform != "darwin", reason="the app in Applications is for a Mac")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def home(tmp_path):
    h = tmp_path / "home"
    h.mkdir()
    return h


def stand_ins(tmp_path):
    """A bin folder with osascript, uv and a browser that write what they were given to <name>.txt."""
    b = tmp_path / "bin"
    b.mkdir(exist_ok=True)
    for name in ("osascript", "uv", "browser"):
        (b / name).write_text(f'#!/bin/bash\n{{ echo "$PWD|$CELLPIPE_FROM_APP|$*"; cat 2>/dev/null; }} >> "{tmp_path}/{name}.txt"\n')
        (b / name).chmod(0o755)
    return b


def run_app(app, home, tmp_path, port, **env):
    """Open the app as Finder does: its script, here with the stand-ins and only this port to look at."""
    b = stand_ins(tmp_path)
    script = os.path.join(app, "Contents", "MacOS", launcher.EXE)
    return subprocess.run([str(script)], env={"HOME": str(home), "PATH": f"{b}:/usr/bin:/bin:/usr/sbin:/sbin", "BROWSER": str(b / "browser"),
                                              "CELLPIPE_PORT": str(port), **env}, capture_output=True, text=True, timeout=30)


def said(tmp_path, name):
    f = tmp_path / f"{name}.txt"
    return f.read_text() if f.exists() else ""


def test_the_app_is_made_with_its_info_icon_and_script(home):
    folder = "/Users/x/Documents/microscopy-image-processing"
    assert launcher.make(folder, str(home), uv="/Users/x/.local/bin/uv", version="1.7.0") == "made"
    app = home / "Applications" / "Microscopy Image Processing.app"
    with open(app / "Contents" / "Info.plist", "rb") as fh:
        p = plistlib.load(fh)
    assert p["CFBundleIdentifier"] == launcher.BUNDLE_ID and p["CFBundleExecutable"] == launcher.EXE and p["CFBundleIconFile"] == "AppIcon"
    assert p["CFBundleName"] == "Microscopy Image Processing" and p["CFBundlePackageType"] == "APPL" and p["CFBundleShortVersionString"] == "1.7.0"
    icon = (app / "Contents" / "Resources" / "AppIcon.icns").read_bytes()
    assert icon == open(os.path.join(ROOT, "web", "AppIcon.icns"), "rb").read() and icon[:4] == b"icns" and b"ic10" in icon   # 1024 px inside
    script = app / "Contents" / "MacOS" / launcher.EXE
    assert os.access(script, os.X_OK)
    text = script.read_text()
    assert f"FOLDER={folder}\n" in text and "UV_AT=/Users/x/.local/bin/uv\n" in text and "start.py" in text
    assert launcher.folder_of(str(app)) == folder
    if os.name != "nt":
        subprocess.run(["bash", "-n", str(script)], check=True)
    assert launcher.make(folder, str(home), uv="/Users/x/.local/bin/uv", version="1.7.0") == "same"
    assert sorted(os.listdir(home / "Applications")) == ["Microscopy Image Processing.app"]     # nothing left from making it


def test_a_folder_with_spaces_and_quotes_is_kept_exactly(home):
    folder = "/Users/x/My Lab's \"scans\" $HOME"
    launcher.make(folder, str(home), uv="")
    assert launcher.folder_of(launcher.where(str(home))) == folder


def test_ours_is_updated_when_the_folder_or_the_app_changes(home):
    launcher.make("/old/place", str(home), uv="")
    app = launcher.where(str(home))
    assert launcher.make("/new/place", str(home), uv="") == "updated" and launcher.folder_of(app) == "/new/place"
    assert launcher.make("/new/place", str(home), uv="", version="9.9.9") == "updated"      # an update changed it
    assert launcher.make("/new/place", str(home), uv="", version="9.9.9") == "same"


@pytest.mark.parametrize("plist", [plistlib.dumps({"CFBundleIdentifier": "com.someone.mine", "CFBundleExecutable": "start"}), None],
                         ids=["another app", "no Info.plist"])
def test_another_app_of_that_name_is_left_alone(home, plist):
    app = launcher.where(str(home))
    os.makedirs(os.path.join(app, "Contents", "MacOS"))
    with open(os.path.join(app, "Contents", "MacOS", "start"), "w") as fh:
        fh.write("#!/bin/sh\necho mine\n")
    if plist:
        with open(os.path.join(app, "Contents", "Info.plist"), "wb") as fh:
            fh.write(plist)

    def tree():
        return {os.path.join(r, f): open(os.path.join(r, f), "rb").read() for r, _, fs in os.walk(home) for f in fs}
    before = tree()
    assert not launcher.ours(app) and launcher.make("/new/place", str(home), uv="") == "other" and tree() == before


def test_made_only_on_a_mac_started_with_start_command_and_not_in_a_git_clone(tmp_path, monkeypatch):
    folder, h = tmp_path / "app", tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("CELLPIPE_MAC_HOME", str(h))
    monkeypatch.setenv("CELLPIPE_LAUNCHER", "1")
    monkeypatch.setattr(launcher.platform, "system", lambda: "Windows")
    assert launcher.ensure(str(folder)) is None and not h.exists()
    monkeypatch.setattr(launcher.platform, "system", lambda: "Linux")
    assert launcher.ensure(str(folder)) is None and not h.exists()
    monkeypatch.setattr(launcher.platform, "system", lambda: "Darwin")
    monkeypatch.delenv("CELLPIPE_LAUNCHER")
    assert launcher.ensure(str(folder)) is None and not h.exists()        # uv run app.py: no app
    monkeypatch.setenv("CELLPIPE_LAUNCHER", "1")
    (folder / ".git").mkdir()
    assert launcher.ensure(str(folder)) is None and not h.exists()
    (folder / ".git").rmdir()
    assert launcher.ensure(str(folder)) == "made" and launcher.folder_of(launcher.where()) == str(folder)
    monkeypatch.delenv("CELLPIPE_FROM_APP", raising=False)
    assert launcher.shown(str(folder)) == {"path": launcher.where(), "from_app": False}
    monkeypatch.setenv("CELLPIPE_FROM_APP", "1")
    assert launcher.shown(str(folder))["from_app"]      # started from it: the page says nothing more
    assert launcher.shown(str(tmp_path / "another copy")) is None
    assert launcher.ensure(str(tmp_path / "another copy")) == "updated"     # Start.command in the folder's new place


def test_a_home_that_cant_be_written_does_not_stop_the_app(tmp_path, monkeypatch):
    (tmp_path / "home").write_text("a file, not a folder")
    monkeypatch.setenv("CELLPIPE_MAC_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CELLPIPE_LAUNCHER", "1")
    monkeypatch.setattr(launcher.platform, "system", lambda: "Darwin")
    assert launcher.ensure(str(tmp_path)) is None


@pytest.mark.skipif(os.name == "nt", reason="needs bash")
def test_opening_it_starts_start_py_in_its_folder_with_a_log(tmp_path, home):
    folder = tmp_path / "the app"
    folder.mkdir()
    (folder / "start.py").write_text("")
    launcher.make(str(folder), str(home), uv=str(stand_ins(tmp_path) / "uv"))
    r = run_app(launcher.where(str(home)), home, tmp_path, free_port())
    assert r.returncode == 0
    for _ in range(100):        # it runs in the background
        if said(tmp_path, "uv"):
            break
        time.sleep(0.05)
    assert said(tmp_path, "uv").splitlines()[0] == f"{folder}|1|run --no-project python start.py"
    log = home / "Library" / "Logs" / "Microscopy Image Processing" / "app.log"
    assert "started from Applications" in log.read_text()
    assert not said(tmp_path, "osascript") and not said(tmp_path, "browser")


@pytest.mark.skipif(os.name == "nt", reason="needs bash")
def test_a_moved_folder_says_where_it_was_and_what_to_do(tmp_path, home):
    gone = tmp_path / "Documents" / "microscopy-image-processing"
    launcher.make(str(gone), str(home), uv="")
    r = run_app(launcher.where(str(home)), home, tmp_path, free_port())
    assert r.returncode == 1
    msg = said(tmp_path, "osascript")
    assert str(gone) in msg and "Start.command" in msg and "display dialog" in msg
    assert not said(tmp_path, "uv") and not (home / "Library").exists()


@pytest.mark.skipif(os.name == "nt", reason="needs bash")
def test_when_the_app_runs_already_it_only_opens_the_page(tmp_path, home):
    class Who(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({"app": launcher.WHO, "copy": "another copy"}).encode()
            self.send_response(200 if self.path == "/api/who" else 404)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Who)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        folder = tmp_path / "app"
        folder.mkdir()
        (folder / "start.py").write_text("")
        launcher.make(str(folder), str(home), uv=str(stand_ins(tmp_path) / "uv"))
        r = run_app(launcher.where(str(home)), home, tmp_path, srv.server_port)
    finally:
        srv.shutdown()
    assert r.returncode == 0
    assert said(tmp_path, "browser").strip().endswith(f"http://127.0.0.1:{srv.server_port}")
    assert not said(tmp_path, "uv")


@mac_only
def test_the_message_is_proper_applescript(tmp_path):
    """Compiled only (osacompile), so nothing is shown."""
    source = re.search(r"<<'END'\n(.*?)\nEND\n", launcher.SCRIPT, re.S)[1]
    subprocess.run(["osacompile", "-o", str(tmp_path / "x.scpt"), "-e", source], check=True, capture_output=True)


def test_quit_stops_the_app(tmp_path):
    a = App(tmp_path, chosen=False)
    try:
        assert a.get("/api/state")["launcher"] is None      # started with uv run app.py: no app in Applications to point to
        req = urllib.request.Request(f"http://127.0.0.1:{a.port}/api/quit", b"{}", {"Content-Type": "text/plain"})
        with pytest.raises(urllib.error.HTTPError):       # a page from another site can't stop it
            urllib.request.urlopen(req, timeout=10)
        assert a.proc.poll() is None
        assert a.post("/api/quit") == {"ok": True}
        assert a.proc.wait(15) == 0
    finally:
        a.stop()


def test_quit_while_processing_asks_first(tmp_path, monkeypatch):
    import app
    monkeypatch.setitem(app.job, "running", True)
    stopped = []

    class Srv:
        code = None

        def shutdown(self):
            stopped.append(1)

    class H:
        server, headers, sent = Srv(), {"Content-Type": "application/json"}, []
        path = "/api/quit"
        elsewhere = staticmethod(lambda: False)
        json_sent = app.Handler.json_sent
        send = lambda self, code, body: self.sent.append((code, body))      # noqa: E731
        fail = lambda self, code, msg: self.sent.append((code, msg))        # noqa: E731
    h = H()
    for body, want in (({}, 409), ({"force": True}, 200)):
        h.body = lambda b=body: b
        app.Handler.do_POST(h)
        assert h.sent[-1][0] == want
    assert h.sent[0][1]["running"] and h.server.code == 0
    time.sleep(0.5)
    assert stopped == [1]


def test_made_in_the_applications_folder_finder_shows_and_the_older_one_goes(tmp_path, home, monkeypatch):
    apps = tmp_path / "Applications"          # stands in for /Applications
    apps.mkdir()
    monkeypatch.setenv("CELLPIPE_MAC_APPS", str(apps))
    old = launcher.home_app(str(home))
    assert launcher.make("/x", h=str(home), uv="") == "made" and os.path.isdir(old)        # given a home: there (as 1.6.2)
    monkeypatch.setenv("CELLPIPE_MAC_HOME", str(home))
    assert launcher.where() == str(apps / (launcher.NAME + ".app"))
    assert launcher.make("/x", uv="") == "made"
    assert os.path.isdir(launcher.where()) and not os.path.exists(old)                    # one app, where Finder shows it
    os.makedirs(os.path.join(old, "Contents"))                                              # someone else's: left alone
    assert launcher.make("/x", uv="") == "same" and os.path.isdir(old)


def test_a_standard_account_gets_it_in_its_home_folder(home, monkeypatch):
    monkeypatch.delenv("CELLPIPE_MAC_APPS", raising=False)
    monkeypatch.setenv("CELLPIPE_MAC_HOME", str(home))
    assert launcher.system_apps() is None and launcher.where() == launcher.home_app()


def test_quit_and_update_only_from_this_page(monkeypatch):
    """A page on another site can POST text/plain without a preflight, also with "application/json" in a parameter:
    neither quits nor updates the app. Only the type application/json itself does, which needs a preflight."""
    import app
    monkeypatch.setitem(app.job, "running", False)
    stopped = []
    monkeypatch.setattr(app.threading, "Timer", lambda t, f: type("T", (), {"start": lambda self: stopped.append(1)})())

    class Srv:
        code = None
        shutdown = None

    class H:
        server, sent = Srv(), []
        elsewhere = staticmethod(lambda: False)
        body = staticmethod(lambda: {"force": True})
        json_sent = app.Handler.json_sent
        send = lambda self, code, body: self.sent.append((code, body))      # noqa: E731
        fail = lambda self, code, msg: self.sent.append((code, msg))        # noqa: E731
    for path in ("/api/quit", "/api/update"):
        for ctype in ("text/plain", "text/plain;x=application/json", "text/plain; charset=application/json",
                      "application/x-www-form-urlencoded; a=application/json", "multipart/form-data; boundary=application/json", ""):
            h = H()
            h.path, h.headers = path, {"Content-Type": ctype}
            app.Handler.do_POST(h)
            assert h.sent[-1] == (400, "not allowed"), (path, ctype)
    assert not stopped and H.server.code is None
    h = H()
    h.path, h.headers = "/api/quit", {"Content-Type": "Application/JSON; charset=utf-8"}
    app.Handler.do_POST(h)
    assert h.sent[-1][0] == 200 and stopped == [1]



@pytest.mark.skipif(os.name == "nt", reason="needs bash")
def test_an_odd_folder_name_starts_start_py_there(tmp_path, home):
    folder = tmp_path / "Lab's \"scans\" $HOME `x` ; a&b"
    folder.mkdir()
    (folder / "start.py").write_text("")
    launcher.make(str(folder), str(home), uv=str(stand_ins(tmp_path) / "uv"))
    assert run_app(launcher.where(str(home)), home, tmp_path, free_port()).returncode == 0
    for _ in range(100):
        if said(tmp_path, "uv"):
            break
        time.sleep(0.05)
    assert said(tmp_path, "uv").splitlines()[0] == f"{folder}|1|run --no-project python start.py"
    assert not said(tmp_path, "osascript")
