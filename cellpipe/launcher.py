"""The Mac app in Applications (or the Windows Start menu entry) that starts this copy, so it opens like any other app: no
Terminal or console window, no folder to find.

The app makes it itself, on the person's own Mac, the first time it starts from Start.command (and again when it is
missing, points at another folder, or an update changed it). Made here and not downloaded, macOS doesn't quarantine it
and asks nothing. It holds no compiled code, so there is nothing to sign: an Info.plist, the icon, and a shell script
that runs start.py in this folder as Start.command does (so updates and their restart keep working), with its output in
~/Library/Logs/Microscopy Image Processing/. A second open while the app runs only opens the page. Standard library only.

On Windows the same is a Start menu shortcut to a small VBScript (in the folder Microscopy Image Processing of
%LOCALAPPDATA%, with the log and the icon), which wscript.exe runs without a window. The shortcut itself is written by PowerShell.
"""
import os
import platform
import plistlib
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "Microscopy Image Processing"
BUNDLE_ID = "io.github.enpuyou.microscopy-image-processing.launcher"     # marks the app as ours: any other is left alone
EXE = "start"
ICON = os.path.join(ROOT, "web", "AppIcon.icns")
WHO = "thb-confocal-process"        # what app.py's /api/who answers, in every copy
PORTS = (8765, 8784)                # the ports app.py tries, first to last

SCRIPT = r"""#!/bin/bash
# Starts Microscopy Image Processing from the folder below, as Start.command does, without a Terminal window.
# Made by the app (cellpipe/launcher.py) on this Mac. Starting Start.command from another folder makes it again.
FOLDER=__FOLDER__
UV_AT=__UV__
LOGS="$HOME/Library/Logs/Microscopy Image Processing"
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

tell() {    # a plain macOS message
  osascript - "$1" >/dev/null 2>&1 <<'END'
on run argv
  display dialog (item 1 of argv) with title "Microscopy Image Processing" buttons {"OK"} default button "OK" with icon caution
end run
END
}
show() { if [ -n "$BROWSER" ]; then "$BROWSER" "$1"; else open "$1"; fi; }

# Running already (this copy or another one): open its page.
if [ -n "$CELLPIPE_PORT" ]; then ports="$CELLPIPE_PORT"; else ports=$(seq __PORTS__); fi
for p in $ports; do
  if curl -fs -m 1 "http://127.0.0.1:$p/api/who" 2>/dev/null | grep -q '"__WHO__"'; then show "http://127.0.0.1:$p"; exit 0; fi
done

if [ ! -f "$FOLDER/start.py" ]; then
  tell "Microscopy Image Processing isn't in its folder any more. It was here:

$FOLDER

If you moved or renamed the folder, double-click Start.command in it once. This app then opens it from there. If you deleted it, download the app again."
  exit 1
fi
if [ -x "$UV_AT" ]; then uv="$UV_AT"; else uv=$(command -v uv); fi
if [ -z "$uv" ]; then
  tell "Microscopy Image Processing needs uv, which isn't on this Mac any more. Double-click Start.command in the app's folder once: it offers to install it.

$FOLDER"
  exit 1
fi

mkdir -p "$LOGS"
log="$LOGS/app.log"
if [ -f "$log" ] && [ "$(stat -f%z "$log")" -gt 5000000 ]; then mv -f "$log" "$LOGS/app.old.log"; fi
printf '\n--- %s  started from Applications: %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$FOLDER" >> "$log"
cd "$FOLDER" || exit 1
CELLPIPE_FROM_APP=1 nohup "$uv" run --no-project python start.py </dev/null >>"$log" 2>&1 &
exit 0
"""


def home():
    """The home folder whose Applications and Library/Logs are used. Tests point CELLPIPE_MAC_HOME at a temporary one."""
    return os.environ.get("CELLPIPE_MAC_HOME") or os.path.expanduser("~")


def system_apps():
    """The Applications folder Finder shows, or None when it can't be used: a standard account can't write there.
    Tests set CELLPIPE_MAC_APPS (or only CELLPIPE_MAC_HOME, and then it isn't used)."""
    own = os.environ.get("CELLPIPE_MAC_APPS")
    if own:
        return own
    if os.environ.get("CELLPIPE_MAC_HOME"):
        return None
    return "/Applications" if os.access("/Applications", os.W_OK) else None


def where(h=None):
    """Where the app is made: in the Applications folder Finder shows if this account may write there (an
    administrator, as most are), else in the one in the home folder, which only Spotlight and Launchpad find."""
    apps = None if h else system_apps()
    return os.path.join(apps or os.path.join(h or home(), "Applications"), NAME + ".app")


def home_app(h=None):
    return os.path.join(h or home(), "Applications", NAME + ".app")


def log_file(h=None):
    return os.path.join(h or home(), "Library", "Logs", NAME, "app.log")


def script(folder=ROOT, uv=""):
    return (SCRIPT.replace("__FOLDER__", shlex.quote(folder)).replace("__UV__", shlex.quote(uv or ""))
            .replace("__PORTS__", "%d %d" % PORTS).replace("__WHO__", WHO))


def info(version=""):
    return {"CFBundleName": NAME, "CFBundleDisplayName": NAME, "CFBundleIdentifier": BUNDLE_ID, "CFBundleExecutable": EXE,
            "CFBundleIconFile": "AppIcon", "CFBundlePackageType": "APPL", "CFBundleInfoDictionaryVersion": "6.0",
            "CFBundleShortVersionString": version or "1", "CFBundleVersion": version or "1", "LSMinimumSystemVersion": "11.0",
            "LSUIElement": True}       # no Dock icon of its own: it only starts the app, whose page is in the browser


def files(folder=ROOT, uv="", version=""):
    """What the app holds: {path in the bundle: (bytes, mode)}."""
    with open(ICON, "rb") as fh:
        icon = fh.read()
    return {"Contents/Info.plist": (plistlib.dumps(info(version)), 0o644),
            f"Contents/MacOS/{EXE}": (script(folder, uv).encode(), 0o755),
            "Contents/Resources/AppIcon.icns": (icon, 0o644)}


def ours(app):
    """True if the app there was made by this app (its bundle id), whatever folder it points at."""
    try:
        with open(os.path.join(app, "Contents", "Info.plist"), "rb") as fh:
            return plistlib.load(fh).get("CFBundleIdentifier") == BUNDLE_ID
    except (OSError, ValueError, plistlib.InvalidFileException):
        return False


def folder_of(app):
    """The folder our app starts, from its script, or None."""
    try:
        with open(os.path.join(app, "Contents", "MacOS", EXE), encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("FOLDER="):
                    return shlex.split(line[len("FOLDER="):])[0]
    except (OSError, ValueError, IndexError):
        pass
    return None


def same(app, want):
    for p, (body, _) in want.items():
        try:
            with open(os.path.join(app, p), "rb") as fh:
                if fh.read() != body:
                    return False
        except OSError:
            return False
    return True


def make(folder=ROOT, h=None, uv=None, version=""):
    """Make or bring up to date the app in <home>/Applications. Returns what happened: 'made', 'updated', 'same', or
    'other' when an app of that name that isn't ours is there (it is left alone)."""
    app = where(h)
    uv = uv if uv is not None else (os.environ.get("UV") or shutil.which("uv") or "")
    want = files(folder, uv, version)
    there = os.path.exists(app)
    if there and not ours(app):
        return "other"
    if there and same(app, want):
        _drop_home_copy(app, h)
        return "same"
    parent = os.path.dirname(app)
    os.makedirs(parent, exist_ok=True)
    new = tempfile.mkdtemp(prefix=".making-", dir=parent)     # made next to it, then swapped in whole
    try:
        for p, (body, mode) in want.items():
            f = os.path.join(new, p)
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f, "wb") as fh:
                fh.write(body)
            os.chmod(f, mode)
        os.chmod(new, 0o755)
        old = None
        if there:
            old = tempfile.mkdtemp(prefix=".old-", dir=parent)
            os.rmdir(old)
            os.rename(app, old)
        os.rename(new, app)
        if old:
            shutil.rmtree(old, ignore_errors=True)
    finally:
        shutil.rmtree(new, ignore_errors=True)
    _drop_home_copy(app, h)
    return "updated" if there else "made"


def _drop_home_copy(app, h=None):
    """Ours in the home folder's Applications, from before (1.6.2 made it there), goes once it is in the one Finder
    shows: two would both turn up in Spotlight."""
    old = home_app(h)
    if app != old and ours(old):
        shutil.rmtree(old, ignore_errors=True)


def wanted(folder=ROOT):
    """Why this copy doesn't make the app, or '' if it does: only on a Mac or Windows, started with Start.command or
    Start.bat (start.py), and not a git clone (a clone is for working on the app, not for using it)."""
    if platform.system() not in ("Darwin", "Windows"):
        return "not a Mac or Windows"
    if not os.environ.get("CELLPIPE_LAUNCHER"):
        return "not started with Start.command"
    if os.path.exists(os.path.join(folder, ".git")):
        return "a git clone"
    return ""


made = {"result": None}


def ensure(folder=ROOT, version=""):
    """Called when the app starts: make the app if this copy wants one. Never stops the app from starting."""
    if wanted(folder):
        return None
    windows = platform.system() == "Windows"
    try:
        made["result"] = (win_make if windows else make)(folder, version=version)
    except Exception as e:      # a read-only home or a full disk: the app works without it
        where_ = "The Start menu entry" if windows else "The app in Applications"
        print(f"{where_} couldn't be made ({type(e).__name__}: {e}).", file=sys.stderr, flush=True)
        made["result"] = None
    return made["result"]


def shown(folder=ROOT):
    """What the page says about the app in Applications: its path if it is ours and opens this copy, and whether this
    start came from it (then the page says nothing)."""
    if platform.system() == "Windows":
        lnk = shortcut()
        if not os.path.isfile(lnk) or not win_ours() or win_folder_of() != folder:
            return None
        return {"path": lnk, "from_app": bool(os.environ.get("CELLPIPE_FROM_APP"))}
    app = where()
    if platform.system() != "Darwin" or not ours(app) or folder_of(app) != folder:
        return None
    return {"path": app, "from_app": bool(os.environ.get("CELLPIPE_FROM_APP"))}


# ---------- Windows: the Start menu entry

VBS_MARK = "' Made by Microscopy Image Processing (cellpipe/launcher.py)."
VBS = VBS_MARK + r'''
' The Start menu entry runs this with wscript.exe: it starts the app from the folder below as Start.bat does, without a
' window, with its output in app.log beside this file. Starting Start.bat from another folder makes it again.
Option Explicit
Dim sh, fso, folder, uv, here, logFile, browser, port, first, last, p, http, found, f
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
folder = "__FOLDER__"
uv = "__UV__"
here = fso.GetParentFolderName(WScript.ScriptFullName)
browser = sh.ExpandEnvironmentStrings("%BROWSER%")

Sub Show(url)
  If browser <> "%BROWSER%" And browser <> "" Then
    sh.Run """" & browser & """ " & url, 0, False
  Else
    sh.Run url, 1, False
  End If
End Sub

Sub Tell(text)
  MsgBox text, vbExclamation, "Microscopy Image Processing"
End Sub

' Running already (this copy or another one): open its page.
first = __FIRST__ : last = __LAST__
port = sh.ExpandEnvironmentStrings("%CELLPIPE_PORT%")
If port <> "%CELLPIPE_PORT%" And port <> "" Then first = CLng(port) : last = CLng(port)
For p = first To last
  found = False
  On Error Resume Next
  Set http = CreateObject("MSXML2.ServerXMLHTTP.6.0")
  http.setTimeouts 1000, 1000, 1000, 1000
  http.open "GET", "http://127.0.0.1:" & p & "/api/who", False
  http.send
  If Err.Number = 0 Then found = (InStr(http.responseText, Chr(34) & "__WHO__" & Chr(34)) > 0)
  Err.Clear
  On Error GoTo 0
  If found Then
    Show "http://127.0.0.1:" & p
    WScript.Quit 0
  End If
Next

If Not fso.FileExists(folder & "\start.py") Then
  Tell "Microscopy Image Processing isn't in its folder any more. It was here:" & vbCrLf & vbCrLf & folder & vbCrLf & vbCrLf & _
       "If you moved or renamed the folder, double-click Start.bat in it once. The Start menu entry then opens it from there. " & _
       "If you deleted it, download the app again."
  WScript.Quit 1
End If
If Not fso.FileExists(uv) Then uv = "uv"
If uv = "uv" Then
  If sh.Run("cmd /c where uv >nul 2>nul", 0, True) <> 0 Then
    Tell "Microscopy Image Processing needs uv, which isn't on this PC any more. Install it from https://docs.astral.sh/uv/, " & _
         "then double-click Start.bat in the app's folder once." & vbCrLf & vbCrLf & folder
    WScript.Quit 1
  End If
End If

logFile = here & "\app.log"
If fso.FileExists(logFile) Then
  If fso.GetFile(logFile).Size > 5000000 Then fso.CopyFile logFile, here & "\app.old.log", True : fso.DeleteFile logFile
End If
Set f = fso.OpenTextFile(logFile, 8, True)
f.WriteLine vbCrLf & "--- " & Now & "  started from the Start menu: " & folder
f.Close
sh.CurrentDirectory = folder
sh.Environment("Process")("CELLPIPE_FROM_APP") = "1"
sh.Run "cmd /c """"" & uv & """ run --no-project python start.py <nul >>""" & logFile & """ 2>&1""", 0, False
'''
# Writes the shortcut. Its parts come in through the environment, never into the command's text.
LNK = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:CP_LNK); $s.TargetPath = $env:CP_TARGET; "
       "$s.Arguments = $env:CP_ARGS; $s.WorkingDirectory = $env:CP_DIR; $s.IconLocation = $env:CP_ICON; "
       "$s.Description = 'Starts Microscopy Image Processing'; $s.Save()")
WIN_ICON = os.path.join(ROOT, "web", "icon.ico")


def win_data():
    """The folder of the script, its icon and the log. Tests set CELLPIPE_WIN_DATA."""
    return os.environ.get("CELLPIPE_WIN_DATA") or os.path.join(
        os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local"), NAME)


def win_menu():
    """The person's own Start menu programs folder. Tests set CELLPIPE_WIN_MENU."""
    return os.environ.get("CELLPIPE_WIN_MENU") or os.path.join(
        os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming"),
        "Microsoft", "Windows", "Start Menu", "Programs")


def shortcut():
    return os.path.join(win_menu(), NAME + ".lnk")


def win_log():
    return os.path.join(win_data(), "app.log")


def vbs(folder=ROOT, uv=""):
    """The script, for this folder. VBScript strings double their quotes; a Windows path never holds one."""
    q = lambda s: (s or "").replace('"', '""')
    return (VBS.replace("__FOLDER__", q(folder)).replace("__UV__", q(uv)).replace("__FIRST__", str(PORTS[0]))
            .replace("__LAST__", str(PORTS[1])).replace("__WHO__", WHO))


def _read(path, mode="r"):
    try:
        with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as fh:
            return fh.read()
    except (OSError, ValueError):
        return None


def win_ours():
    """True if the script the shortcut runs is ours."""
    return (_read(os.path.join(win_data(), "start.vbs")) or "").startswith(VBS_MARK)


def win_folder_of():
    """The folder our Start menu entry starts, or None."""
    for line in (_read(os.path.join(win_data(), "start.vbs")) or "").splitlines():
        if line.startswith('folder = "') and line.endswith('"'):
            return line[len('folder = "'):-1].replace('""', '"')
    return None


def _write(path, body):
    with open(path + ".tmp", "wb") as fh:
        fh.write(body)
    os.replace(path + ".tmp", path)


def write_shortcut(lnk, target, args, workdir, icon):
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", LNK], check=True, capture_output=True,
                   env={**os.environ, "CP_LNK": lnk, "CP_TARGET": target, "CP_ARGS": args, "CP_DIR": workdir, "CP_ICON": icon},
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def win_make(folder=ROOT, uv=None, version=""):
    """Make or bring up to date the Start menu entry. Returns 'made', 'updated', 'same', or 'other' when a shortcut of that
    name that isn't ours is there (it is left alone)."""
    lnk, data = shortcut(), win_data()
    script_path, icon = os.path.join(data, "start.vbs"), os.path.join(data, "icon.ico")
    there = os.path.exists(lnk)
    if there and not win_ours():
        return "other"
    uv = uv if uv is not None else (os.environ.get("UV") or shutil.which("uv") or "")
    want = vbs(folder, uv).replace("\n", "\r\n").encode("utf-8")
    with open(WIN_ICON, "rb") as fh:
        want_icon = fh.read()
    if there and _read(script_path, "rb") == want and _read(icon, "rb") == want_icon:
        return "same"
    os.makedirs(data, exist_ok=True)
    os.makedirs(win_menu(), exist_ok=True)
    _write(script_path, want)
    _write(icon, want_icon)
    wscript = os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32", "wscript.exe")
    write_shortcut(lnk, wscript, f'"{script_path}"', folder, icon)
    return "updated" if there else "made"
