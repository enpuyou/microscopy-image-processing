@echo off
rem Double-click to start Microscopy Image Processing on Windows. Keep this window open while you use the page.
cd /d "%~dp0"
where uv >nul 2>nul || (
  echo This app needs 'uv'. Install it from https://docs.astral.sh/uv/ then double-click this file again.
  pause
  exit /b 1
)
echo Starting (the first start sets things up and takes a minute)...
rem One line on purpose: an update can replace this file while it runs.
uv run --no-project python start.py & pause & exit /b
