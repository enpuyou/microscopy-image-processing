"""What an installed copy needs: its files, its libraries, and a real update from one running version to the next.
Nothing is downloaded here; release.py --check does the same with a new install before a release."""
import ast
import fnmatch
import glob
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import tomllib
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from importlib import metadata

import pytest
from conftest import ROOT
from test_updates import make_zip

import start
from cellpipe import updates


def shipped():
    """The files a release has: all of the app's, without those .gitattributes leaves out."""
    with open(os.path.join(ROOT, ".gitattributes")) as fh:
        out = [ln.split()[0].lstrip("/") for ln in fh if "export-ignore" in ln]
    files = [os.path.relpath(p, ROOT) for g in ("*.py", "pyproject.toml", "uv.lock", ".python-version", "Start.*", "cellpipe/*.py", "web/**")
             for p in glob.glob(os.path.join(ROOT, g), recursive=True) if os.path.isfile(p)]
    return [f.replace(os.sep, "/") for f in files if not any(fnmatch.fnmatch(f, o) or f.startswith(o + os.sep) for o in out)]


def project(name="pyproject.toml"):
    with open(os.path.join(ROOT, name), "rb") as fh:
        return tomllib.load(fh)


def test_every_library_is_asked_for():
    """A library that is only on this computer would stop the app on every other one."""
    asked = {d.split(">")[0].split("=")[0].split("[")[0].strip().lower() for d in project()["project"]["dependencies"]}
    of, mine = metadata.packages_distributions(), {"cellpipe", *(f[:-3] for f in shipped() if f.endswith(".py"))}
    for f in shipped():
        if not f.endswith(".py") or f.endswith("particles_ij.py"):      # Fiji is optional
            continue
        with open(os.path.join(ROOT, f), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | \
            {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and not n.level}
        others = {n.split(".")[0] for n in names} - set(sys.stdlib_module_names) - mine - {"scyjava"}      # comes with Fiji
        assert f != "start.py" or not others                            # runs before anything is installed
        assert all(asked & {d.lower() for d in of[n]} for n in others), (f, others)


def test_the_lock_fits_the_project():
    p = project()["project"]
    locked = next(x for x in project("uv.lock")["package"] if x["name"] == p["name"])
    want = {d["name"] + d.get("specifier", "") for d in locked["metadata"]["requires-dist"] if "marker" not in d}
    assert want == {d.replace(" ", "") for d in p["dependencies"]} and locked["version"] == p["version"]


@pytest.mark.skipif(os.name == "nt", reason="needs bash")
def test_start_command_can_be_read():
    subprocess.run(["bash", "-n", os.path.join(ROOT, "Start.command")], check=True)
    assert os.access(os.path.join(ROOT, "Start.command"), os.X_OK)


def test_a_running_version_updates_itself_to_this_one(tmp_path):
    """The whole way: the app runs, Update is clicked, the files are swapped, and this version starts and is kept."""
    home, out = tmp_path / "app", tmp_path / "github"
    out.mkdir()
    for f in shipped():
        os.makedirs((home / f).parent, exist_ok=True)
        shutil.copy2(os.path.join(ROOT, f), home / f)
    new = project()["project"]["version"]
    (home / "pyproject.toml").write_text((home / "pyproject.toml").read_text().replace(f'version = "{new}"', 'version = "0.0.1"'))
    (home / "web" / "app.js").write_text("// the old page")
    shutil.rmtree(home / "web" / "fonts")
    (home / "app_config.json").write_text(json.dumps({"input": "", "output": str(tmp_path / "mine"), "recent": []}))
    body = make_zip({f: open(os.path.join(ROOT, f), "rb").read() for f in shipped()}, new)
    (out / updates.ZIP).write_bytes(body)
    (out / updates.INFO).write_text(json.dumps({"version": new, "notes": ["x"], "sha256": hashlib.sha256(body).hexdigest()}))

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    github = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(out)))
    threading.Thread(target=github.serve_forever, daemon=True).start()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    running, log = [], open(tmp_path / "log.txt", "w")

    def run(args, root):        # as start.run, with the libraries that are here
        env = {**os.environ, "CELLPIPE_LAUNCHER": "1", "CELLPIPE_PORT": str(port), "CELLPIPE_RESULTS_HOME": str(tmp_path / "results"),
               "CELLPIPE_UPDATE_URL": f"http://127.0.0.1:{github.server_port}"}
        env.pop("CELLPIPE_CONFIG", None)
        running.append(subprocess.Popen([sys.executable, "app.py", "--no-browser"], cwd=root, env=env, stdout=log, stderr=log))
        return running[-1].wait()

    def ask(path, body=None):
        r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=20) as f:
            return f.read()

    def wait(version):
        for _ in range(600):
            try:
                u = json.loads(ask("/api/update"))
                if u["version"] == version and (u["last"] or {}).get("state") != "trying":
                    return u
            except (OSError, ValueError):
                pass
            time.sleep(0.05)
        pytest.fail(f"version {version} didn't start: " + (tmp_path / "log.txt").read_text()[-2000:])
    t = threading.Thread(target=start.main, args=([], str(home), run), daemon=True)
    t.start()
    try:
        assert wait("0.0.1")["newer"]
        ask("/api/update", b"{}")
        assert wait(new)["last"] == {"from": None, "to": new, "state": "done"}
        with open(os.path.join(ROOT, "web", "app.js"), "rb") as fh:
            assert ask("/web/app.js") == fh.read()
        with open(os.path.join(ROOT, "web", "fonts", "geist-latin.woff2"), "rb") as fh:     # in a folder the old version doesn't have
            assert ask("/web/fonts/geist-latin.woff2") == fh.read()
        assert json.loads(ask("/api/state"))["config"]["output"] == str(tmp_path / "mine") and len(running) == 2
    finally:
        running[-1].terminate()
        t.join(10)
        github.shutdown()
        log.close()
