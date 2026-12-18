"""What the app does differently on Windows. Run on every system: Windows' calls are stood in for, so a Mac checks them
too; the Windows runner on GitHub runs them for real where it can."""
import ast
import glob
import json
import os
import sys
import types

import pytest
from test_opening import program  # noqa: F401  (a fixture)
from test_saving import make, put

from cellpipe import pipeline, survey

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ---------- results saved on one system and saved again on the other

def test_saved_lists_use_slashes(tmp_path):
    final = str(tmp_path / "out" / "A")
    pipeline.save_folder(make(tmp_path / "w1" / "A"), final, "1")
    files = json.load(open(os.path.join(final, "run_info.json")))["files"]
    assert "images/Captured_green.png" in files and not [f for f in files if "\\" in f]


def test_a_list_written_on_windows_still_knows_its_files(tmp_path):
    """Before 1.11 Windows stored images\\x.png: every file looked added by someone, and the next list was almost empty."""
    final = str(tmp_path / "out" / "A")
    pipeline.save_folder(make(tmp_path / "w1" / "A"), final, "1")
    ri = os.path.join(final, "run_info.json")
    info = json.load(open(ri))
    json.dump({**info, "files": [f.replace("/", "\\") for f in info["files"]]}, open(ri, "w"))
    put(os.path.join(final, "mine", "notes.txt"))
    assert pipeline.added_files(final) == {"mine/notes.txt"}
    pipeline.save_folder(make(tmp_path / "w2" / "A"), final, "2")
    files = json.load(open(ri))["files"]
    assert "images/Captured_green.png" in files and "mine/notes.txt" not in files
    assert open(os.path.join(final, "mine", "notes.txt")).read() == "mine"


# ---------- text in UTF-8 whatever the system's code page

def _text_writes(path):
    """Lines that open a text file for writing without saying its encoding."""
    tree = ast.parse(open(path, encoding="utf-8").read())
    bad = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "open" and len(n.args) >= 2:
            mode = n.args[1].value if isinstance(n.args[1], ast.Constant) else ""
            if isinstance(mode, str) and set(mode) & set("wa") and "b" not in mode and not any(k.arg == "encoding" for k in n.keywords):
                bad.append(f"{os.path.relpath(path, ROOT)}:{n.lineno}")
    return bad


def test_text_is_written_in_utf8():
    """On Windows Python writes in the code page: a scan name outside it (é is fine, β or 中 are not) stopped processing."""
    files = [os.path.join(ROOT, f) for f in ("app.py", "start.py", "process.py")] + glob.glob(os.path.join(ROOT, "cellpipe", "*.py"))
    assert [b for f in files for b in _text_writes(f)] == []


def test_the_app_runs_in_utf8_mode(monkeypatch, tmp_path):
    import start
    seen = {}
    monkeypatch.setattr(start.subprocess, "call", lambda cmd, cwd, env: seen.update(env) or 0)
    start.run([], str(tmp_path))
    assert seen["PYTHONUTF8"] == "1"


def test_warnings_with_any_name(tmp_path, monkeypatch):
    import pandas as pd
    summary = pd.DataFrame([dict(file="Captured β 中", layout_flags="", green_count=1)])
    monkeypatch.setattr(pipeline, "_qc", lambda s, S: ["odd"])
    pipeline._write_tables(str(tmp_path), summary, [], ["Captured β 中: tilted"], {})
    assert open(tmp_path / "warnings.txt", encoding="utf-8").read() == "Captured β 中: tilted\nCaptured β 中: odd\n"


# ---------- Explorer, the Recycle Bin, keeping awake

@pytest.fixture
def windows(program, monkeypatch):  # noqa: F811
    """The app as if on Windows; what it starts is written down in windows.ran."""
    class Ran(list):
        pass
    ran = Ran()
    monkeypatch.setattr(program.platform, "system", lambda: "Windows")
    monkeypatch.setattr(program.subprocess, "run", lambda cmd, **kw: ran.append((cmd, kw)))
    monkeypatch.setattr(program.subprocess, "Popen", lambda cmd, **kw: ran.append((cmd, kw)))
    monkeypatch.setattr(program.os, "startfile", lambda f: ran.append((["startfile", f], {})), raising=False)
    ran.app = program
    return ran


def test_explorer_shows_a_file_selected(windows, tmp_path):
    f = tmp_path / "My results" / "summary.csv"
    put(str(f))
    windows.app.show_in_finder(str(f))
    assert windows == [(f'explorer /select,"{os.path.normpath(str(f))}"', {})]     # not opened in Excel
    windows.clear()
    windows.app.show_in_finder(str(f.parent))
    assert windows == [(["startfile", str(f.parent)], {})]


@pytest.mark.parametrize("name", ["Bob's scans", "a'; Remove-Item -Recurse C:\\; '", "$(whoami)"])
def test_the_recycle_bin_takes_any_name(windows, tmp_path, name):
    f = tmp_path / name
    windows.app.trash(str(f))
    (cmd, kw), = windows
    assert name not in " ".join(cmd) and kw["env"]["CELLPIPE_TRASH"] == os.path.abspath(str(f)) and kw["check"]
    assert "$env:CELLPIPE_TRASH" in cmd[-1] and "DeleteDirectory" in cmd[-1] and "DeleteFile" in cmd[-1]


@pytest.mark.skipif(os.name != "nt", reason="the real Recycle Bin is on Windows")
def test_the_real_recycle_bin(program, tmp_path):  # noqa: F811
    for name in ("Bob's scans", "plain"):
        put(str(tmp_path / name / "x.csv"))
        put(str(tmp_path / (name + ".csv")))
        program.trash(str(tmp_path / name))
        program.trash(str(tmp_path / (name + ".csv")))
        assert not os.path.exists(tmp_path / name) and not os.path.exists(tmp_path / (name + ".csv"))


def test_windows_is_kept_awake_while_processing(program, monkeypatch):  # noqa: F811
    asked = []
    kernel = types.SimpleNamespace(SetThreadExecutionState=asked.append)
    monkeypatch.setattr(program.platform, "system", lambda: "Windows")
    monkeypatch.setattr(program.ctypes, "windll", types.SimpleNamespace(kernel32=kernel), raising=False)
    awake = program.stay_awake()
    for _ in range(100):
        if asked:
            break
        awake.thread.join(0.01)
    assert asked == [0x80000001]        # continuous, system required
    awake.terminate()
    awake.wait()
    assert asked == [0x80000001, 0x80000000] and not awake.thread.is_alive()


# ---------- OneDrive online-only scans

@pytest.mark.parametrize("attrs, away", [(0x20, False), (0x400000 | 0x20, True), (0x1000, True), (0x40000, True)])
def test_online_only_files_are_offloaded(monkeypatch, attrs, away):
    st = types.SimpleNamespace(st_file_attributes=attrs)
    monkeypatch.setattr(survey.os, "stat", lambda p: st)
    assert survey.is_offloaded("C:\\Users\\x\\OneDrive\\Captured.nd2") is away


# ---------- long paths

def test_a_path_too_long_for_windows_stops_that_folder(program, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(program, "long_paths_on", lambda: False)
    program.fits_path("WT1_P1", str(tmp_path / "scans" / "WT1_P1"))     # a short path: nothing to say
    monkeypatch.setitem(program.config, "output", str(tmp_path / ("x" * 200)))
    with pytest.raises(ValueError, match="260 characters"):
        program.fits_path("WT1_P1", str(tmp_path / "scans" / "WT1_P1"))
    monkeypatch.setattr(program, "long_paths_on", lambda: True)
    program.fits_path("WT1_P1", str(tmp_path / "scans" / "WT1_P1"))


def test_a_long_path_error_says_so(program, monkeypatch):  # noqa: F811
    monkeypatch.setattr(program, "long_paths_on", lambda: False)
    e = FileNotFoundError(2, "No such file", "C:\\" + "x" * 270)
    assert "260 characters" in program.plain(e)


@pytest.mark.skipif(sys.platform == "win32", reason="off Windows only")
def test_long_paths_are_fine_off_windows(program):  # noqa: F811
    assert program.long_paths_on() is True


# ---------- the Start menu entry

@pytest.fixture
def menu(tmp_path, monkeypatch):
    """Windows' Start menu and app data in tmp_path; the shortcuts PowerShell would write are noted in menu.made."""
    from cellpipe import launcher
    monkeypatch.setenv("CELLPIPE_WIN_MENU", str(tmp_path / "Programs"))
    monkeypatch.setenv("CELLPIPE_WIN_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("CELLPIPE_LAUNCHER", "1")
    monkeypatch.delenv("CELLPIPE_FROM_APP", raising=False)
    monkeypatch.setattr(launcher.platform, "system", lambda: "Windows")
    made = []

    def write(lnk, *rest):
        made.append((lnk, *rest))
        open(lnk, "w").close()
    if os.name != "nt":
        monkeypatch.setattr(launcher, "write_shortcut", write)
    launcher.made_shortcuts = made
    return launcher


def test_the_start_menu_entry_is_made_and_kept_up_to_date(menu, tmp_path):
    folder = str(tmp_path / "Bob's app & co")
    os.makedirs(folder)
    assert menu.ensure(folder, "1.11.0") == "made"
    script = os.path.join(menu.win_data(), "start.vbs")
    body = open(script, "rb").read()
    assert body.count(b"\r\n") == body.count(b"\n") and menu.win_ours() and menu.win_folder_of() == folder
    assert open(os.path.join(menu.win_data(), "icon.ico"), "rb").read()[:4] == b"\0\0\1\0"
    assert os.path.isfile(menu.shortcut())
    if os.name != "nt":
        (lnk, target, args, workdir, icon), = menu.made_shortcuts
        assert target.endswith("wscript.exe") and args == f'"{script}"' and workdir == folder and icon.endswith("icon.ico")
    assert menu.ensure(folder, "1.11.0") == "same"
    assert menu.shown(folder) == {"path": menu.shortcut(), "from_app": False}
    assert menu.shown(str(tmp_path / "another copy")) is None
    os.makedirs(tmp_path / "another copy")
    assert menu.ensure(str(tmp_path / "another copy")) == "updated" and menu.win_folder_of() == str(tmp_path / "another copy")


def test_another_start_menu_entry_of_that_name_is_left_alone(menu, tmp_path):
    os.makedirs(menu.win_menu())
    open(menu.shortcut(), "w").write("someone else's")
    assert menu.ensure(str(tmp_path)) == "other" and open(menu.shortcut()).read() == "someone else's"


def test_no_start_menu_entry_in_a_git_clone_or_without_start_bat(menu, tmp_path, monkeypatch):
    os.makedirs(tmp_path / "clone" / ".git")
    assert menu.ensure(str(tmp_path / "clone")) is None
    monkeypatch.delenv("CELLPIPE_LAUNCHER")
    assert menu.ensure(str(tmp_path)) is None and not os.path.exists(menu.shortcut())


def test_a_start_menu_that_cant_be_written_does_not_stop_the_app(menu, tmp_path, monkeypatch):
    (tmp_path / "data").write_text("a file, not a folder")
    assert menu.ensure(str(tmp_path)) is None


def test_the_script_runs_start_py_hidden_and_checks_first(menu):
    text = menu.vbs("C:\\Users\\Bob\\app", "C:\\Users\\Bob\\.local\\bin\\uv.exe")
    assert text.startswith(menu.VBS_MARK) and 'folder = "C:\\Users\\Bob\\app"' in text
    assert 'run --no-project python start.py' in text and ', 0, False' in text.splitlines()[-1]       # 0: no window
    assert text.index("/api/who") < text.index("start.py\") Then") < text.index("run --no-project")    # running already, moved, then start
    assert "For p = 8765 To 8784" not in text and "first = 8765 : last = 8784" in text
