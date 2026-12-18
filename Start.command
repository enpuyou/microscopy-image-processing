#!/bin/bash
# Double-click to start Microscopy Image Processing. Keep this window open while you use the page.
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:/opt/homebrew/bin:$PATH"
finish() { echo; echo "$1"; read -r -p "Press Enter to close."; exit "${2:-1}"; }
if ! command -v uv >/dev/null 2>&1; then
  echo "This app needs 'uv', a small tool that installs the right Python for it."
  read -r -p "Install uv now? [Y/n] " ans
  case "$ans" in
    [Nn]*) finish "Nothing was installed. See https://docs.astral.sh/uv/ to install uv yourself." ;;
  esac
  script=$(curl -LsSf https://astral.sh/uv/install.sh) && [ -n "$script" ] && echo "$script" | sh
  export PATH="$HOME/.local/bin:$PATH"
  command -v uv >/dev/null 2>&1 || finish "uv couldn't be installed. Check the internet connection, then double-click Start.command again."
fi
echo "Starting (the first start sets things up and takes a minute or two)..."
uv run --no-project python start.py || finish "The app stopped with a problem. If a download failed above, check the internet connection, then double-click Start.command again."
finish "Stopped." 0
