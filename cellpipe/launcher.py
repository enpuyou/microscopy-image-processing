"""The Mac app in Applications that starts this copy, so it opens like any other app: no Terminal, no folder to find.

The app makes it itself, on the person's own Mac, the first time it starts from Start.command (and again when it is
missing, points at another folder, or an update changed it). Made here and not downloaded, macOS doesn't quarantine it
and asks nothing. It holds no compiled code, so there is nothing to sign: an Info.plist, the icon, and a shell script
that runs start.py in this folder as Start.command does (so updates and their restart keep working), with its output in
~/Library/Logs/Microscopy Image Processing/. A second open while the app runs only opens the page. Standard library only.
"""
import os
import platform
import plistlib
import shlex
import shutil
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
    """Why this copy doesn't make the app, or '' if it does: only on a Mac, started with Start.command (start.py),
    and not a git clone (a clone is for working on the app, not for using it)."""
    if platform.system() != "Darwin":
        return "not a Mac"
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
    try:
        made["result"] = make(folder, version=version)
    except Exception as e:      # a read-only home or a full disk: the app works without it
        print(f"The app in Applications couldn't be made ({type(e).__name__}: {e}).", file=sys.stderr, flush=True)
        made["result"] = None
    return made["result"]


def shown(folder=ROOT):
    """What the page says about the app in Applications: its path if it is ours and opens this copy, and whether this
    start came from it (then the page says nothing)."""
    app = where()
    if platform.system() != "Darwin" or not ours(app) or folder_of(app) != folder:
        return None
    return {"path": app, "from_app": bool(os.environ.get("CELLPIPE_FROM_APP"))}
