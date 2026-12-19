"""Reads playlists from the Music app on this Mac. It only reads; nothing in Music is changed."""

import json
import subprocess

from jukebox.match import Track

# The id arrives as an argument, never pasted into the script.
_SCRIPT = """
function run(argv) {
  const music = Application("Music");
  if (!argv.length) {
    return JSON.stringify(music.playlists()
      .filter(p => p.class() !== "libraryPlaylist" && p.specialKind() === "none")
      .map(p => ({id: p.persistentID(), name: p.name()})));
  }
  const found = music.playlists.whose({persistentID: argv[0]})();
  if (!found.length) return "null";
  const tracks = found[0].tracks;
  const empty = !tracks().length;  // asking an empty list for names raises
  return JSON.stringify({name: found[0].name(), titles: empty ? [] : tracks.name(),
    artists: empty ? [] : tracks.artist(), albums: empty ? [] : tracks.album()});
}
"""


class NotAllowed(Exception):
    """macOS has not let this app talk to Music."""


def _run(*args: str):
    done = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", _SCRIPT, *args],
                          capture_output=True, text=True, timeout=120)  # includes the permission prompt
    if done.returncode:
        if "-1743" in done.stderr:
            raise NotAllowed
        raise OSError("Music did not answer")
    return json.loads(done.stdout)


def playlists() -> list[dict]:
    return sorted(_run(), key=lambda p: p["name"].casefold())


def fetch_playlist(pid: str) -> tuple[str, list[Track], int]:
    """LookupError if the playlist is gone."""
    found = _run(pid)
    if found is None:
        raise LookupError(pid)
    rows = zip(found["titles"], found["artists"], found["albums"])
    tracks = [Track(position, title, artist or "Unknown artist", album or "", None)
              for position, (title, artist, album) in enumerate(rows, 1) if title]
    return found["name"], tracks, len(found["titles"]) - len(tracks)
