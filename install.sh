#!/bin/bash
set -e

if ! command -v uv &>/dev/null; then
  echo "Installing uv..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.cargo/bin:$HOME/.local/bin:$PATH"
fi

if ! python3.12 --version &>/dev/null; then
  uv python install 3.12
fi

echo "Installing teams-skill..."
uv tool install . --force --reinstall
echo "Installing playwright browsers..."
uv run playwright install chromium
echo "Done. teams-cli is now available."
