import io
import json

import pytest

from jukebox import youtube
from jukebox.match import Track


def test_playlist_links():
    pid = "PL" + "a" * 32
    for link in [f"https://music.youtube.com/playlist?list={pid}&si=x",
                 f" https://www.youtube.com/watch?v=abc&list={pid} "]:
        assert youtube.playlist_id(link) == pid
    for bad in [f"https://evil.com/playlist?list={pid}", f"http://youtube.com/playlist?list={pid}",
                "https://www.youtube.com/watch?v=abc",
                "https://youtube.com/playlist?list=../x", "https://["]:
        assert youtube.playlist_id(bad) is None


def item(title, channel):
    return {"snippet": {"title": title, "videoOwnerChannelTitle": channel}}


def test_videos_become_songs():
    tracks, skipped = youtube.parse_items([
        item("Song", "Band - Topic"),
        item("Band - Other (Official Video)", "Some Label"),
        item("Band – Third (Live) [Lyrics]", "fan"),
        item("Fourth (Remix Official Audio)", "BandVEVO"),
        {"snippet": {"title": "Deleted video"}},
    ])
    assert [(t.position, t.title, t.artist) for t in tracks] == [
        (1, "Song", "Band"), (2, "Other", "Band"), (3, "Third (Live)", "Band"),
        (4, "Fourth (Remix Official Audio)", "Band")]
    assert skipped == 1


def test_fetch_follows_pages_and_keeps_the_key_out_of_the_address(monkeypatch):
    replies = [{"items": [{"snippet": {"title": "Mix"}}]},
               {"items": [item("A", "B - Topic")], "nextPageToken": "n"},
               {"items": [item("C", "B - Topic")]}]
    requests = []

    def urlopen(request, timeout):
        requests.append(request)
        return io.BytesIO(json.dumps(replies.pop(0)).encode())

    monkeypatch.setattr(youtube, "urlopen", urlopen)
    name, tracks, skipped = youtube.fetch_playlist("secret", "PLx")
    assert (name, len(tracks), skipped) == ("Mix", 2, 0)
    assert tracks[1] == Track(2, "C", "B", "", None)
    assert not any("secret" in r.full_url for r in requests)
    assert "pageToken=n" in requests[2].full_url


def test_a_playlist_youtube_will_not_show(monkeypatch):
    monkeypatch.setattr(youtube, "urlopen", lambda r, timeout: io.BytesIO(b'{"items": []}'))
    with pytest.raises(LookupError):
        youtube.fetch_playlist("k", "PLx")
