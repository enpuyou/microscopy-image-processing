"""Opens a page of the app without a window and runs a script in it: in Chrome, or in Safari's engine (Mac).
Nothing is installed for it: what isn't on this computer can't be used."""
import glob
import json
import os
import shutil
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
# what went wrong while the page was open, also before the script started
WATCH = """window.TROUBLE=[];
addEventListener('error',e=>TROUBLE.push(e.message?`${e.message} (${(e.filename||'').split('/').pop()}:${e.lineno})`:`not loaded: ${e.target.src||e.target.href}`),true);
addEventListener('unhandledrejection',e=>TROUBLE.push('not handled: '+(e.reason?.message||e.reason)));"""


def chrome():
    """A Chrome that needs no window, or None. Not on Windows: the pipe to it is passed as Unix file numbers. The page is
    the same there (Edge is Chrome's engine), so the Macs test it."""
    if os.name == "nt":
        return None
    shells = sorted(glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell")))
    app = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    return os.environ.get("CELLPIPE_TEST_CHROME") or (shells[-1] if shells else app if os.path.exists(app) else shutil.which("chromium"))


def in_chrome(url, script, folder, size=(1280, 900), seconds=60):
    """What the script returns. Only this computer can be reached from the page."""
    down, to_page = os.pipe()
    from_page, up = os.pipe()
    # Chrome reads commands from 3 and answers on 4
    start = [sys.executable, "-c", "import fcntl,os,sys;a,b=(fcntl.fcntl(int(x),fcntl.F_DUPFD,10) for x in sys.argv[1:3]);"
             "os.dup2(a,3);os.dup2(b,4);os.execv(sys.argv[3],sys.argv[3:])", str(down), str(up)]
    p = subprocess.Popen([*start, chrome(), "--headless=new", "--remote-debugging-pipe", f"--user-data-dir={folder}", "--no-first-run",
                          "--use-mock-keychain", "--disable-background-networking", "--disable-component-update", "--mute-audio",
                          "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1", f"--window-size={size[0]},{size[1]}"],
                         pass_fds=(down, up), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.close(down), os.close(up)
    late = threading.Timer(seconds, p.kill)
    late.start()
    n = [0]
    try:
        with os.fdopen(to_page, "wb", 0) as out, os.fdopen(from_page, "rb") as answers:
            def messages():
                got = b""
                while part := answers.read1(65536):
                    got += part
                    while b"\0" in got:
                        one, got = got.split(b"\0", 1)
                        yield json.loads(one)
                raise RuntimeError(f"Chrome stopped, or the page took more than {seconds} seconds")
            come = messages()

            def ask(method, session=None, **params):
                n[0] += 1
                out.write(json.dumps({"id": n[0], "method": method, "params": params, **({"sessionId": session} if session else {})}).encode() + b"\0")
                m = next(m for m in come if m.get("id") == n[0])
                assert "error" not in m, m
                return m["result"]
            tab = ask("Target.createTarget", url="about:blank")["targetId"]
            s = ask("Target.attachToTarget", targetId=tab, flatten=True)["sessionId"]
            ask("Page.enable", s)
            ask("Page.addScriptToEvaluateOnNewDocument", s, source=WATCH)
            ask("Page.navigate", s, url=url)
            next(m for m in come if m.get("method") == "Page.loadEventFired")
            r = ask("Runtime.evaluate", s, expression=f"(async()=>{{{script}\n}})()", awaitPromise=True, returnByValue=True)
            assert "exceptionDetails" not in r, r["exceptionDetails"]
            return r["result"].get("value")
    finally:
        late.cancel()
        p.kill()
        p.wait()


def in_safari(url, script, folder, size=(1280, 900), seconds=90):
    """The same in Safari's engine (WebKit), which is part of every Mac."""
    for name, text in (("watch.js", WATCH), ("script.js", script)):
        with open(os.path.join(folder, name), "w") as fh:
            fh.write(text)
    r = subprocess.run(["swift", os.path.join(HERE, "safari.swift"), url, folder, *map(str, size)], capture_output=True, text=True, timeout=seconds)
    assert r.returncode == 0, r.stdout + r.stderr
    return json.loads(r.stdout)
