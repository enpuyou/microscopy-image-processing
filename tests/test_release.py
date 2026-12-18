"""What an installed copy needs: its files, its libraries, and a real update from one running version to the next.
Nothing is downloaded here; release.py --check does the same with a new install before a release."""
import ast
import fnmatch
import glob
import hashlib
import json
import os
import re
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

# about 30 s in all: not in --quick; change runs them when release.py, run.py or the updater change
pytestmark = pytest.mark.slow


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
    running, log, stopping = [], open(tmp_path / "log.txt", "w"), threading.Event()

    def run(args, root):        # as start.run, with the libraries that are here
        if stopping.is_set():   # the test is over: start.main would otherwise start the app again after it is stopped
            return 0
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
        stopping.set()
        for p in running:       # every copy started, so none is left running after the test
            p.terminate()
        for p in running:
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()
        t.join(10)
        github.shutdown()
        log.close()


# ---------- what release.py --publish asks for before anything leaves this computer, and the check GitHub makes before it
# publishes the draft. A made-up project in a temporary git repository, its "GitHub" a folder next to it and a stand-in gh:
# nothing goes over the network.

FAKE_GH = """#!/bin/sh
echo "$@" >> "$FAKE_GH_LOG"
case "$1 $2" in
  "auth status") exit "${FAKE_GH_AUTH:-0}" ;;
  "api "*) [ -z "$FAKE_GH_DOWN" ] || exit 1; cat "$FAKE_GH_RELEASES" 2>/dev/null || echo "[]" ;;
esac
"""


class Project:
    def __init__(self, tmp, monkeypatch):
        import release
        self.r, self.dir, self.log = release, tmp / "work", tmp / "gh.log"
        bin_ = tmp / "bin"
        bin_.mkdir()
        (bin_ / "gh").write_text(FAKE_GH)
        (bin_ / "gh").chmod(0o755)
        for k in [k for k in os.environ if k.startswith("GIT_")]:     # from a git hook: would point git at the project's own repository
            monkeypatch.delenv(k)
        self.releases = tmp / "releases.json"        # what the stand-in GitHub has published (gh api .../releases)
        for k, v in dict(PATH=f"{bin_}{os.pathsep}{os.environ['PATH']}", FAKE_GH_LOG=str(self.log), FAKE_GH_RELEASES=str(self.releases),
                         GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t",
                         GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1").items():
            monkeypatch.setenv(k, v)
        monkeypatch.setattr(release, "ROOT", str(self.dir))
        monkeypatch.setattr(release, "DIST", str(self.dir / "dist"))
        self.origin = tmp / "origin.git"
        self.git("init", "-q", "--bare", str(self.origin), cwd=tmp)
        self.dir.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("remote", "add", "origin", str(self.origin))
        self.write({".gitattributes": "/tests export-ignore\n/docs export-ignore\n", "app.py": "print(1)\n", "README.md": "Read me\n",
                    "tests/test_x.py": "def test_x(): pass\n", "docs/RELEASES.md": "notes\n",
                    "pyproject.toml": '[project]\nname = "x"\nversion = "1.0.0"\ndependencies = ["numpy"]\n',
                    "uv.lock": '[[package]]\nname = "x"\nversion = "1.0.0"\n'})
        self.reviewed = self.commit("the work")

    def git(self, *a, cwd=None):
        return subprocess.run(["git", *a], cwd=cwd or self.dir, check=True, capture_output=True, text=True).stdout.strip()

    def write(self, files):
        for f, text in files.items():
            os.makedirs((self.dir / f).parent, exist_ok=True)
            (self.dir / f).write_text(text)

    def commit(self, message, files=None):
        self.write(files or {})
        self.git("add", "-A")
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def review(self, commit=None, result="passed", version="1.0.0", more=""):
        return self.commit("review", {f"docs/reviews/{version}.md": f"Reviewed commit {commit or self.reviewed}: {result}\n\n- [x] all steps\n\n"
                                                                    f"{more}## What this release contains\n\nA new plot.\n"})

    def build(self, tested=True, version="1.0.0", level="full"):
        """dist/ for HEAD, installed (--check) and, if tested, with the release tests (of this level) passed for HEAD."""
        dist = self.dir / "dist"
        self.r.build(version, ["new"], dist=str(dist))
        sha = json.loads((dist / "version.json").read_text())["sha256"]
        (dist / "checked.json").write_text(json.dumps({"sha256": sha}))
        if tested:
            (dist / "release-tests.json").write_text(json.dumps({"commit": self.git("rev-parse", "HEAD"), "sha256": sha, "level": level}))

    def publish(self):
        """What publish stopped with ('' if it went through), and what was pushed to the stand-in GitHub."""
        try:
            self.r.publish()
            why = ""
        except SystemExit as e:
            why = str(e.code)
        refs = subprocess.run(["git", "for-each-ref", "--format=%(refname)"], cwd=self.origin, capture_output=True, text=True).stdout.split()
        return why, refs

    def released(self, version="1.0.0"):
        """The gh release create line, if one was made."""
        return next((ln for ln in (self.log.read_text().splitlines() if self.log.exists() else []) if ln.startswith(f"release create v{version}")), "")


@pytest.fixture
def proj(tmp_path, monkeypatch):
    if os.name == "nt":
        pytest.skip("the stand-in gh is a shell script; releases are made on the Mac")
    p = Project(tmp_path, monkeypatch)
    (p.dir / ".gitignore").write_text("dist/\n")
    p.commit("ignore dist")
    p.reviewed = p.git("rev-parse", "HEAD")
    return p


def test_publish_makes_only_a_draft_when_everything_is_there(proj):
    proj.review()
    proj.build()
    why, refs = proj.publish()
    made = proj.released()
    assert why == "" and refs == ["refs/heads/main", "refs/tags/v1.0.0"]
    assert " --draft " in made and "--target " + proj.git("rev-parse", "HEAD") in made     # GitHub publishes it after its tests
    assert "release edit" not in proj.log.read_text()


def test_publish_needs_the_release_tests(proj):
    proj.review()
    proj.build(tested=False)
    why, refs = proj.publish()
    assert "release tests haven't passed" in why and "tests/run.py release" in why and refs == [] and not proj.released()


def test_publish_needs_the_release_tests_of_this_code(proj):
    proj.review()
    proj.build()
    proj.commit("a test changed", {"tests/test_x.py": "def test_x(): assert 1\n"})     # not in the ZIP, but tested no more
    why, refs = proj.publish()
    assert "release tests passed for another commit" in why and "tests/test_x.py" in why and refs == []


def test_tests_added_after_the_review_keep_it_but_need_the_release_tests(proj):
    proj.review()
    proj.commit("the tests the review asked for", {"tests/test_y.py": "def test_y(): pass\n"})
    assert proj.r.review("1.0.0") == ""          # the review still counts: tests aren't shipped
    proj.build(tested=False)
    why, refs = proj.publish()
    assert "release tests haven't passed" in why and refs == []
    proj.build()
    assert proj.publish()[0] == ""


def test_publish_needs_a_committed_review(proj):
    proj.build()
    why, refs = proj.publish()
    assert "docs/reviews/1.0.0.md isn't committed" in why and refs == []
    proj.write({"docs/reviews/1.0.0.md": f"Reviewed commit {proj.reviewed}: passed\n"})      # written, not committed
    assert "isn't committed" in proj.publish()[0]


@pytest.mark.parametrize("first, says", [("Looks good", "must be  Reviewed commit"), (None, "review failed"),
                                         ("Reviewed commit 0123456789abcdef: passed", "isn't in the history")])
def test_publish_needs_a_review_that_passed_for_a_known_commit(proj, first, says):
    if first:
        proj.commit("review", {"docs/reviews/1.0.0.md": first + "\n"})
    else:
        proj.review(result="failed")
    proj.build()
    why, refs = proj.publish()
    assert says in why and refs == []


@pytest.mark.parametrize("body, says", [("- [ ] all steps\n\n## What this release contains\n\nA new plot.\n", "aren't ticked"),
                                        ("- [x] all steps\n\n## What this release contains\n\n<!-- to write -->\n\n## Found\n\nnothing\n", "needs the overview"),
                                        ("- [x] all steps\n", "needs the overview")], ids=["unticked", "empty-overview", "no-overview"])
def test_publish_needs_every_step_of_the_review_and_the_overview(proj, body, says):
    proj.commit("review", {"docs/reviews/1.0.0.md": f"Reviewed commit {proj.reviewed}: passed\n\n{body}"})
    proj.build()
    why, refs = proj.publish()
    assert says in why and refs == []


def test_the_template_is_refused_until_filled_in(proj):
    t = open(os.path.join(ROOT, "docs", "reviews", "TEMPLATE.md")).read()
    proj.commit("review", {"docs/reviews/1.0.0.md": t.replace("<hash>", proj.reviewed)})
    proj.build()
    assert "aren't ticked" in proj.publish()[0]


def test_publish_refuses_code_changed_after_the_review(proj):
    proj.commit("a fix", {"app.py": "print(2)\n"})         # tests may change after it (see above), the app may not
    proj.review(proj.reviewed)
    proj.build()
    why, refs = proj.publish()
    assert "The review isn't for this code" in why and "app.py changed after" in why and refs == []


def test_after_the_review_notes_and_the_version_may_change(proj):
    proj.commit("Version 1.0.0", {"pyproject.toml": (proj.dir / "pyproject.toml").read_text().replace("1.0.0", "1.1.0"),
                                  "uv.lock": (proj.dir / "uv.lock").read_text().replace("1.0.0", "1.1.0"),
                                  "README.md": "Read me, new\n", "docs/RELEASES.md": "more notes\n"})
    proj.review(proj.reviewed)
    proj.build()
    assert proj.publish()[0] == ""
    assert proj.r.changed_since(proj.reviewed) == []
    proj.commit("a library", {"pyproject.toml": (proj.dir / "pyproject.toml").read_text().replace('"numpy"', '"numpy", "scipy"')})
    assert proj.r.changed_since(proj.reviewed) == ["pyproject.toml"]


def test_publish_needs_gh_logged_in(proj, monkeypatch):
    monkeypatch.setenv("FAKE_GH_AUTH", "1")
    proj.review()
    proj.build()
    why, refs = proj.publish()
    assert "gh auth login" in why and refs == [] and not proj.released()


def test_github_publishes_only_a_draft_that_is_exactly_the_tagged_commit(proj, tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("release_check", os.path.join(ROOT, ".github", "release_check.py"))
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    proj.build()
    dist, root = proj.dir / "dist", str(proj.dir)
    assert check.problems(str(dist), "v1.0.0", root) == []
    assert "the tag v1.1.0" in check.problems(str(dist), "v1.1.0", root)[0]
    proj.commit("changed after the build", {"app.py": "print(2)\n"})
    assert check.problems(str(dist), "v1.0.0", root) == ["1 files differ from the tagged commit: app.py"]
    proj.commit("back", {"app.py": "print(1)\n"})
    info = json.loads((dist / "version.json").read_text())
    (dist / "version.json").write_text(json.dumps({**info, "sha256": "0" * 64}))
    assert check.problems(str(dist), "v1.0.0", root) == ["the ZIP isn't the one version.json describes"]
    r = subprocess.run([sys.executable, os.path.join(ROOT, ".github", "release_check.py"), str(dist), "v1.0.0"],
                       cwd=root, capture_output=True, text=True)
    assert r.returncode == 1 and r.stderr.startswith("Not published")
    (dist / "version.json").write_text(json.dumps(info))
    assert (dist / "thb-confocal-process.zip").read_bytes() == (dist / "microscopy-image-processing.zip").read_bytes()
    (dist / "thb-confocal-process.zip").write_bytes(b"other")      # what copies from before 1.6.2 download
    assert check.problems(str(dist), "v1.0.0", root) == ["thb-confocal-process.zip isn't the same file as microscopy-image-processing.zip"]


def test_the_release_tests_are_recorded_only_for_a_clean_commit(proj, monkeypatch):
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    import run
    monkeypatch.setattr(run, "ROOT", str(proj.dir))
    proj.build(tested=False)
    rec = proj.dir / "dist" / "release-tests.json"
    head = run.clean_commit()
    assert head == proj.git("rev-parse", "HEAD")
    proj.write({"app.py": "print(3)\n"})                     # changed while the tests ran
    assert run.clean_commit() is None
    run.record(head, "full")
    assert not rec.exists()
    proj.write({"app.py": "print(1)\n"})
    run.record(head, "full")
    assert {k: v for k, v in json.loads(rec.read_text()).items() if k != "at"} == \
        {"commit": head, "sha256": json.loads((proj.dir / "dist" / "version.json").read_text())["sha256"], "version": "1.0.0",
         "kind": "minor", "level": "full"}
    proj.review()
    assert proj.publish()[0] == ""                           # only the review came after: still these tests


def test_hooks_and_ci_files_need_no_tests_and_stay_out_of_the_zip():
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    import run
    assert run.needed([".github/workflows/ci.yml", ".githooks/pre-push", "docs/reviews/1.6.0.md"])[0] == set()
    assert not [f for f in shipped() if f.startswith((".github", ".githooks", "docs"))]
    with open(os.path.join(ROOT, ".gitattributes")) as fh:
        assert {"/.github", "/.githooks", "/docs", "/tests"} <= {ln.split()[0] for ln in fh if "export-ignore" in ln}


# ---------- the kind of a release (patch, minor, major) and what each needs

@pytest.mark.parametrize("version, last, kind", [("1.6.1", "1.6.0", "patch"), ("1.7.0", "1.6.0", "minor"), ("2.0.0", "1.6.9", "major"),
                                                  ("1.0.0", None, "minor"), ("1.6.10", "1.6.9", "patch")])
def test_the_kind_follows_from_the_version(version, last, kind):
    import release
    assert release.kind(version, last) == (kind, "")


@pytest.mark.parametrize("version", ["1.6.2", "1.8.0", "3.0.0", "1.6.0", "1.5.9", "1.7.1", "2.1.0", "1.6", "v1.6.1"])
def test_a_version_that_skips_or_goes_back_is_refused(version):
    import release
    k, why = release.kind(version, "1.6.0")
    assert k is None and "\n" not in why
    assert "1.6.1 (patch), 1.7.0 (minor) or 2.0.0 (major)" in why or "isn't a version" in why


def test_the_kind_is_from_the_last_tag_and_a_big_patch_is_pointed_out(proj):
    proj.git("tag", "v1.0.0")
    assert proj.r.kind_of("1.0.1") == ("patch", "1.0.0", "")
    proj.git("tag", "v1.0.1")
    assert proj.r.kind_of("1.0.1")[:2] == ("patch", "1.0.0")         # its own tag doesn't count
    assert proj.r.kind_of("1.0.3")[0] is None
    proj.git("tag", "-d", "v1.0.1")
    proj.commit("a fix", {"app.py": "print(2)\n"})
    assert proj.r.bigger_than_patch("1.0.0") == []
    assert "\nBut" not in proj.r.advice("1.0.1")[1]
    proj.commit("more", {"cellpipe/new.py": "x = 1\n", "app.py": 'if p == "/api/new":\n    pass\nopen("run_info.json")\n',
                         "web/app.js": "x;\n" * 500})
    big = proj.r.bigger_than_patch("1.0.0")
    assert big[:3] == ["new files in cellpipe/ (cellpipe/new.py)", "new endpoints (/api/new)", "lines naming result files or run_info.json changed"]
    assert re.fullmatch(r"(\d+) lines of the app's code changed", big[3]) and int(big[3].split()[0]) > 500
    k, says = proj.r.advice("1.0.1")
    assert k == "patch" and "looks like a minor (1.1.0)" in says
    assert proj.r.advice("1.1.0") == ("minor", "Version 1.1.0 is a minor release after 1.0.0.")


@pytest.fixture
def runner(proj, monkeypatch):
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    import run
    monkeypatch.setattr(run, "ROOT", str(proj.dir))
    monkeypatch.setattr(run, "names", lambda: ["app", "page", "report", "sharing", "release", "updates"])
    proj.git("tag", "v1.0.0")
    return run


def test_a_patch_runs_the_tests_of_what_changed_and_safari_only_for_the_pages(proj, runner):
    proj.commit("Version 1.0.1", {"pyproject.toml": (proj.dir / "pyproject.toml").read_text().replace("1.0.0", "1.0.1"),
                                  "cellpipe/report.py": "x = 1\n", "README.md": "new\n"})
    proj.build(tested=False, version="1.0.1")
    level, tests, more, _ = runner.plan()
    assert (level, tests, more) == ("patch", {"report", "sharing"}, ["--release"])       # the version line and notes need none
    proj.commit("the page", {"web/app.js": "x;\n"})
    level, tests, more, _ = runner.plan()
    assert (level, tests, more) == ("patch", {"report", "sharing", "page", "suggest"}, ["--release", "--safari"])
    assert runner.plan(full=True)[:3] == ("full", runner.names(), ["--safari", "--release"])
    proj.build(tested=False, version="1.1.0")
    assert runner.plan()[:3] == ("full", runner.names(), ["--safari", "--release"])
    proj.build(tested=False, version="1.2.0")
    with pytest.raises(SystemExit, match="doesn't follow the last release 1.0.0"):
        runner.plan()


def test_a_patch_publishes_without_a_review_when_its_tests_passed(proj):
    proj.git("tag", "v1.0.0")
    proj.commit("a fix", {"app.py": "print(2)\n"})
    proj.build(version="1.0.1", level="patch")
    why, refs = proj.publish()
    assert why == "" and refs == ["refs/heads/main", "refs/tags/v1.0.1"] and proj.released("1.0.1")


def test_a_patch_still_needs_its_tests_of_this_commit(proj):
    proj.git("tag", "v1.0.0")
    proj.build(version="1.0.1", level="patch")
    proj.commit("a test after the tests", {"tests/test_x.py": "def test_x(): assert 1\n"})
    assert "release tests passed for another commit" in proj.publish()[0]
    proj.build(version="1.0.1", tested=False)
    assert "release tests haven't passed" in proj.publish()[0]


def test_a_minor_needs_a_review_and_the_full_tests(proj):
    proj.git("tag", "v1.0.0")
    proj.build(version="1.1.0")
    assert "docs/reviews/1.1.0.md isn't committed" in proj.publish()[0]
    proj.review(version="1.1.0")
    proj.build(version="1.1.0", level="patch")
    why, refs = proj.publish()
    assert "is a minor release and needs the full release tests, but the patch level ran" in why and "--full" in why and refs == []
    proj.build(version="1.1.0")
    assert proj.publish()[0] == ""


def test_a_release_whose_tests_have_no_level_is_refused(proj):
    proj.git("tag", "v1.0.0")
    proj.commit("a fix", {"app.py": "print(2)\n"})
    proj.build(version="1.0.1", level=None)          # recorded before there were levels
    assert "but the unknown level ran" in proj.publish()[0]


def test_a_major_needs_the_major_section_ticked(proj):
    proj.git("tag", "v1.0.0")
    proj.review(version="2.0.0")
    proj.build(version="2.0.0")
    assert "needs the section  ## Major" in proj.publish()[0]
    proj.review(version="2.0.0", more="## Major (major only)\n\n- [ ] walked through every step\n\n")
    assert "aren't ticked" in proj.publish()[0]
    proj.review(version="2.0.0", more="## Major (major only)\n\n- [x] walked through every step\n\n")
    proj.build(version="2.0.0")
    assert proj.publish()[0] == ""


def test_a_minor_review_may_keep_the_untouched_major_section(proj):
    t = open(os.path.join(ROOT, "docs", "reviews", "TEMPLATE.md")).read()
    filled = re.sub(r"- \[ \]", "- [x]", t.split("## Major")[0]) + "## Major" + t.split("## Major")[1]
    filled = filled.replace("<hash>", proj.reviewed).replace("<!-- A short overview", "Plots and fixes.\n<!--")
    assert "## Major (major only)" in filled and "- [ ]" in filled
    proj.git("tag", "v1.0.0")
    proj.commit("review", {"docs/reviews/1.1.0.md": filled})
    proj.build(version="1.1.0")
    assert proj.publish()[0] == ""


# ---------- version.json lists what was new in every published version, so a copy that is behind shows all it gets

def test_the_history_is_every_published_release_newest_first(proj):
    rel = lambda tag, body, **kw: {"tag_name": tag, "body": body, "draft": False, "prerelease": False, **kw}
    proj.releases.write_text(json.dumps([
        rel("v1.1.0", "- Plots\r\n- Faster\r\n"), rel("v1.2.0", "- Not out yet", draft=True), rel("v1.1.1", "- Try me", prerelease=True),
        rel("v1.0.0", "Some words\n- First\n-  \n"), rel("v1.3.0", "- Newer than this build"), rel("nightly", "- x"), rel("v1.0.1", None)]))
    proj.r.build("1.2.0", ["Colonies"], dist=str(proj.dir / "dist"))
    info = json.loads((proj.dir / "dist" / "version.json").read_text())
    assert info["notes"] == ["Colonies"] and info["version"] == "1.2.0"     # as before: copies without the history read these
    assert info["history"] == [{"version": "1.2.0", "notes": ["Colonies"]}, {"version": "1.1.0", "notes": ["Plots", "Faster"]},
                               {"version": "1.0.1", "notes": []}, {"version": "1.0.0", "notes": ["First"]}]


def test_the_history_keeps_the_newest_forty(proj):
    proj.releases.write_text(json.dumps([{"tag_name": f"v1.0.{i}", "body": f"- fix {i}"} for i in range(60)]))
    proj.r.build("2.0.0", ["Big"], dist=str(proj.dir / "dist"))
    h = json.loads((proj.dir / "dist" / "version.json").read_text())["history"]
    assert len(h) == 40 and h[0]["version"] == "2.0.0" and h[1] == {"version": "1.0.59", "notes": ["fix 59"]}


def test_no_build_without_the_published_releases(proj, monkeypatch):
    monkeypatch.setenv("FAKE_GH_DOWN", "1")
    with pytest.raises(SystemExit, match="gh auth status"):
        proj.r.build("1.0.0", ["new"], dist=str(proj.dir / "dist"))
    assert not (proj.dir / "dist").exists()
    monkeypatch.setenv("PATH", str(proj.dir / "nowhere"))             # no gh at all
    with pytest.raises(SystemExit, match="published releases"):
        proj.r.build("1.0.0", ["new"], dist=str(proj.dir / "dist"))
