#!/bin/sh
# Builds dist/Jukebox.app. Run again after changing the code.
set -e
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements-desktop.txt
.venv/bin/pyinstaller --noconfirm --windowed --name Jukebox --icon Jukebox.icns \
  --osx-bundle-identifier local.jukebox --add-data jukebox/static:jukebox/static desktop.py
# Bring saved playlists across now: the packaged app cannot see the project folder.
.venv/bin/python -c 'from jukebox.server import data_dir; data_dir()'
echo "Built dist/Jukebox.app"
