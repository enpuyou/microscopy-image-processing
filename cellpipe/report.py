"""The text of a problem report, for the app's "Report a problem".

Nothing is sent from here. The page shows the text, the person can change it, and then opens GitHub's own
"new issue" page with it filled in. Issues are public, so paths and the names of scan folders are left out.
"""
import collections
import platform
import re
import sys
import traceback

from . import updates

REPO = "https://github.com/enpuyou/microscopy-image-processing"
errors = collections.deque(maxlen=3)        # the last ones of this run, newest last
PATH = re.compile(r"(?:[A-Za-z]:\\|(?<![\w:/.])/)[^\n'\"]*[^\n'\" .,;:)]")


def note_error():
    """Remember the error being handled: what it was and where in the app, without the values."""
    kind, e, tb = sys.exc_info()
    if kind:
        at = [f"{re.split(r'[/\\]', f.filename)[-1]}:{f.lineno} {f.name}" for f in traceback.extract_tb(tb)][-4:]
        errors.append(f"{kind.__name__}: {e} [{' > '.join(at)}]")


def clean(text, names=()):
    text = PATH.sub(lambda m: m[0] if m[0].startswith("/api/") else "(path)", str(text))
    for n in sorted((n for n in names if n), key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(n)}(?!\w)", names[n] if isinstance(names, dict) else "(folder)", text)
    return " ".join(text.split())[:400]


def system():
    if platform.system() == "Darwin":
        return f"macOS {platform.mac_ver()[0]} ({platform.machine()})"
    return f"{platform.system()} {platform.release()} ({platform.machine()})"


def text(page, about, problems, names, steps=(), folder=()):
    """page, problems and steps come from the browser: what is open, the messages it got and what was clicked lately.
    folder: facts about the open scan folder."""
    page = {k: clean(v, names) for k, v in page.items()}
    lines = [f"App {updates.VERSION}, Python {platform.python_version()}, {system()}",
             *(f"{label}: {page[k]}" for k, label in (("step", "Page"), ("layer", "Layer"), ("window", "Window"), ("browser", "Browser")) if page.get(k)),
             *about]
    seen = list(dict.fromkeys([clean(p, names) for p in list(problems)[-5:]] + [clean(e, names) for e in errors]))
    part = lambda title, items: ["", title] + [f"- {x}" for x in items] if items else []
    return "\n".join([f"- {x}" for x in lines] + part("Last steps, newest first:", [clean(s, names)[:90] for s in list(steps)[-12:]][::-1]) +
                     part("Last messages:", seen) + part("The open folder:", [clean(x, names) for x in folder]))
