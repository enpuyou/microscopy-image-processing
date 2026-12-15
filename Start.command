#!/bin/bash
# Double-click to start THB Confocal Process. Keep this window open while you use the page.
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:/opt/homebrew/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "This app needs 'uv' (a small tool that installs the right Python for it, inside this folder only)."
  read -r -p "Install uv now? [y/N] " ans
  if [[ "$ans" =~ ^[Yy] ]]; then
    curl -LsSf https://astral.sh/uv/install.sh | sh || { echo "Install failed."; read -r -p "Press Enter to close."; exit 1; }
    export PATH="$HOME/.local/bin:$PATH"
  else
    echo "See https://docs.astral.sh/uv/ to install it yourself."; read -r -p "Press Enter to close."; exit 1
  fi
fi
echo "Starting (the first start sets things up and takes a minute)..."
uv run --no-project python start.py
read -r -p "Stopped. Press Enter to close."
