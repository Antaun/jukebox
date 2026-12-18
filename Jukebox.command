#!/bin/sh
# Double-click to start Jukebox. Closing the window that opens stops it.
cd "$(dirname "$0")" || exit 1
url=http://127.0.0.1:8765

# Already running: just show it.
if curl -s -m 2 "$url" | grep -q '<title>Jukebox</title>'; then
  exec open "$url"
fi

# First run, or a setup that did not finish.
if ! .venv/bin/python -c 'import mutagen' 2>/dev/null; then
  echo "Setting up Jukebox (first run only)..."
  python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt || {
    echo "Setup did not finish. Check your internet connection and that Python 3.11 or newer is installed."
    printf 'Press Return to close.'; read -r _
    exit 1
  }
fi

exec .venv/bin/python -u -m jukebox.server
