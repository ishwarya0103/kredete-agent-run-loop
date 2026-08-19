#!/usr/bin/env bash
# One-command way to run the app: creates the venv if missing, installs/updates
# dependencies only if requirements.txt changed since the last run, then starts the server.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

VENV_DIR=".venv"
REQUIREMENTS="backend/requirements.txt"
STAMP_FILE="$VENV_DIR/.requirements.installed"

if [ ! -d "$VENV_DIR" ]; then
  echo "Creating virtual environment in $VENV_DIR ..."
  python3 -m venv "$VENV_DIR"
fi

# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"

if [ ! -f "$STAMP_FILE" ] || [ "$REQUIREMENTS" -nt "$STAMP_FILE" ]; then
  echo "Installing dependencies..."
  pip install -q -r "$REQUIREMENTS"
  touch "$STAMP_FILE"
else
  echo "Dependencies already up to date."
fi

echo "Starting server on http://localhost:8000 ..."
exec uvicorn backend.main:app --port 8000
