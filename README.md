# Jukebox

**Turn a Spotify, YouTube Music or Apple Music playlist into a tidy folder of the music you own.**

Paste a playlist link or pick one from Apple Music, see where to buy each song, and drop in your audio files. Jukebox
matches them to the playlist, then copies them, named, tagged and in order, into their own
folder. It runs on your Mac and never downloads audio.

![Matching dropped files to playlist tracks](docs/screenshots/review.png)

![A playlist with store links and progress](docs/screenshots/playlist.png)

*Screenshots use a made-up sample playlist.*

## How it works

- **Python standard library** web server and a single HTML page. The app itself needs one
  library, `mutagen`, for audio tags. The desktop build adds `pywebview` and `PyInstaller`.
- **Spotify sign-in with PKCE**, so there is no client secret. The renewal token is kept in
  the macOS Keychain.
- **Careful matching:** file tags or names are compared with each track, and anything
  uncertain waits for you to accept it.
- **Safe copying:** originals are left alone and existing files are never overwritten.
- **Local only:** the server listens on `127.0.0.1` and rejects requests from other websites.
- **No database or accounts:** one person uses it on one computer, so small files are enough.

The first time you open it, a setup page asks for your keys. Return to it any time with
**Connections** in the sidebar. There is no account or password.

## What you need
- Python 3.11+.
- For Spotify links: Spotify Premium (Spotify requires it for a developer app) and a free
  Spotify developer app, set up once:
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

The app isn't signed by an Apple developer, so macOS warns if you copy a build to another Mac;
build it there instead. Then drag `dist/Jukebox.app` into Applications. It opens in its own window, and Spotify sign-in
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
- Your Spotify sign-in is saved in the macOS Keychain. **Sign out of Spotify** removes it.
- YouTube Music links need your own free API key (steps on the setup page), also kept in the
  Keychain. Playlists must be public or unlisted. Artist and title are guessed from video names,
  so check them.
- **Choose from Apple Music** reads playlists from the Music app on your Mac and changes nothing
  there. macOS asks once to allow it. Someone else's playlist has to be added to your library
  first. Cover art is filled in from iTunes, so it appears slowly and only for exact matches.
- iTunes links fill in slowly, about 20 songs a minute.
- File names include the song's position. If you reorder the playlist, filed songs are still
  recognised, but keep their old numbers. A song listed twice is matched by position only.

## Tests

    .venv/bin/pip install pytest
    .venv/bin/python -m pytest

## License

[MIT](LICENSE)
