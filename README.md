# Jukebox

Paste a Spotify playlist link, see where to buy each song, and drop in the audio files
you already own. Copies are named, tagged and sorted into a folder that matches the
playlist. It runs on your computer only and never downloads audio.

## What you need
- Python 3.11+.
- Spotify Premium (Spotify requires it for a developer app).
- A free Spotify developer app, set up once:
  1. Open <https://developer.spotify.com/dashboard> and choose **Create app**.
  2. Any name and description will do. Add this redirect URI exactly:
     `http://127.0.0.1:8765/callback`
  3. Tick **Web API**, save, and copy the **Client ID**. You do not need the client secret.

## Install
From this folder:

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt

## Desktop app

    ./build_app.sh

Then drag `dist/Jukebox.app` into Applications. It opens in its own window, and Spotify sign-in
happens in your browser. Build it again after changing the code. Saved playlists live in
`~/Library/Application Support/Jukebox`. Close any other running copy before opening it.

## Run

Double-click **Jukebox.command** in this folder. It sets itself up the first time, opens the
app, and keeps a Terminal window open: close that window to stop Jukebox.

Or from a terminal:

    .venv/bin/python -m jukebox.server

It opens <http://127.0.0.1:8765> (use that address, not `localhost`). Paste the client ID,
sign in, paste a playlist link and drop files onto the page. Check the matches, then press
**Sort** to copy them into the folder. Press Ctrl+C to stop.

## Good to know
- Copies go to `~/Music/Jukebox/<playlist>/`. Your originals are never moved,
  changed or overwritten.
- MP3, M4A, FLAC and OGG files up to 200 MB.
- Files waiting for Sort are forgotten when you stop the app. Add them again.
- Sign-in is forgotten when you stop the app, and lasts about an hour.
- iTunes links fill in slowly, about 20 songs a minute.
- File names include the song's position, so if you reorder the playlist, songs filed
  earlier show as not in the folder until you add them again.

## Tests

    .venv/bin/pip install pytest
    .venv/bin/python -m pytest
