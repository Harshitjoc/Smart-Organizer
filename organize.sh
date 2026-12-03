#!/bin/sh
# Smart Organizer launcher for Linux / macOS:  chmod +x organize.sh && ./organize.sh
cd "$(dirname "$0")" || exit 1
PY=$(command -v python3 || command -v python) || {
  echo "Python 3 not found. Install it:  sudo apt install python3  |  brew install python"; exit 1; }
exec "$PY" smart_organizer_v2.py
