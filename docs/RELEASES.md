# Releases

People get a new version only when you make a release; ordinary pushes don't reach them. In a `git clone`, with
everything committed:

```
uv run --no-project python release.py 1.1.0 "What's new, in a short line" "Another line"
uv run --no-project python release.py --check
uv run --no-project python release.py --publish
```

The first sets the version, runs the tests and builds the files in `dist/`. The second installs that build as a new user
would, with nothing downloaded before, and updates the version that is out now to it. The third pushes and publishes, and
refuses if the second hasn't passed for this build. `--check` works on a Mac.

`.venv/bin/python tests/run.py release`, after the build, runs every test side by side, the pages in Chrome and in Safari's engine, and then
`release.py --check`.
