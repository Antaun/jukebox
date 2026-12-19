import subprocess
import sys

import pytest

from jukebox import apple
from jukebox.match import Track

# Stands in for the Music app, so the real script runs without touching a library.
FAKE_MUSIC = """
function fakeMusic() {
  const list = (name, id, kind, special, songs) => {
    const tracks = () => songs;
    // a function's own "name" cannot be assigned
    Object.defineProperty(tracks, "name", {value: () => songs.map(s => s[0])});
    tracks.artist = () => songs.map(s => s[1]);
    tracks.album = () => songs.map(s => s[2]);
    return {name: () => name, persistentID: () => id, class: () => kind,
            specialKind: () => special, tracks};
  };
  const all = [list("Library", "L", "libraryPlaylist", "none", []),
               list("Folder", "F", "folderPlaylist", "folder", []),
               list("road", "B", "subscriptionPlaylist", "none", []),
               list("Mix", "A", "userPlaylist", "none", [["Song", "Band", "LP"], ["", "", ""], ["Solo", "", ""]])];
  const playlists = () => all;
  playlists.whose = q => () => all.filter(p => p.persistentID() === q.persistentID);
  return {playlists};
}
"""


@pytest.mark.skipif(sys.platform != "darwin", reason="runs the script with macOS osascript")
def test_reads_playlists_and_songs(monkeypatch):
    script = apple._SCRIPT.replace('Application("Music")', "fakeMusic()")
    assert script != apple._SCRIPT  # never fall through to the real app
    monkeypatch.setattr(apple, "_SCRIPT", FAKE_MUSIC + script)
    assert apple.playlists() == [{"id": "A", "name": "Mix"}, {"id": "B", "name": "road"}]
    assert apple.fetch_playlist("A") == (
        "Mix", [Track(1, "Song", "Band", "LP", None), Track(3, "Solo", "Unknown artist", "", None)], 1)
    assert apple.fetch_playlist("B") == ("road", [], 0)
    with pytest.raises(LookupError):
        apple.fetch_playlist("Z")


def test_refused_permission_is_told_apart(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(
        a, 1, "", "execution error: Not authorized to send Apple events to Music. (-1743)"))
    with pytest.raises(apple.NotAllowed):
        apple.playlists()
