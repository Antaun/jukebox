import io
import json
from urllib.parse import parse_qs, urlsplit

import pytest

from jukebox import spotify
from jukebox.spotify import playlist_id, parse_items


def test_playlist_id():
    pid = "37i9dQZF1DXcBWIGoYBM5M"
    assert playlist_id(f"https://open.spotify.com/playlist/{pid}?si=abc") == pid
    assert playlist_id(f" https://open.spotify.com/intl-de/playlist/{pid} ") == pid
    assert playlist_id(f"spotify:playlist:{pid}") == pid
    for bad in ["https://evil.com/playlist/" + pid, "https://open.spotify.com/album/" + pid,
                "https://open.spotify.com/playlist/../me", ""]:
        with pytest.raises(ValueError):
            playlist_id(bad)


SONG = {"type": "track", "name": "Song", "artists": [{"name": "A"}, {"name": "B"}],
        "album": {"name": "Al", "images": [{"url": "https://img/1"}]}}


def test_parse_skips_unusable_entries():
    song = {"type": "track", "name": "Song", "artists": [{"name": "A"}],
            "album": {"name": "Al", "images": []}}
    tracks, skipped = parse_items([
        {"item": song}, {"item": None}, {"is_local": True, "item": song},
        {"item": {**song, "type": "episode"}}, {"track": song},
    ])
    assert [x.position for x in tracks] == [1, 5]
    assert skipped == 3


def test_parse_fields():
    [track], skipped = parse_items([{"item": SONG}, {"item": {**SONG, "name": ""}}])
    assert (track.title, track.artist, track.album, track.art_url) == ("Song", "A", "Al", "https://img/1")
    assert skipped == 1


def test_auth_url():
    # Verifier and challenge from RFC 7636 appendix B.
    url = urlsplit(spotify.auth_url("cid", "st", "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"))
    assert (url.scheme, url.netloc, url.path) == ("https", "accounts.spotify.com", "/authorize")
    assert {k: v[0] for k, v in parse_qs(url.query).items()} == {
        "client_id": "cid", "response_type": "code", "state": "st",
        "redirect_uri": "http://127.0.0.1:8765/callback",
        "scope": "playlist-read-private playlist-read-collaborative",
        "code_challenge_method": "S256",
        "code_challenge": "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM",
    }


def fake_urlopen(monkeypatch, *replies):
    requests, queue = [], list(replies)

    def urlopen(request, timeout):
        requests.append(request)
        return io.BytesIO(json.dumps(queue.pop(0)).encode())

    monkeypatch.setattr(spotify, "urlopen", urlopen)
    return requests


def test_exchange_code(monkeypatch):
    requests = fake_urlopen(monkeypatch, {"access_token": "tok"})
    assert spotify.exchange_code("cid", "c0de", "ver") == ("tok", None)
    [request] = requests
    assert request.full_url == "https://accounts.spotify.com/api/token"
    assert parse_qs(request.data.decode()) == {
        "grant_type": ["authorization_code"], "code": ["c0de"], "client_id": ["cid"],
        "code_verifier": ["ver"], "redirect_uri": ["http://127.0.0.1:8765/callback"],
    }


def test_fetch_playlist_follows_pages(monkeypatch):
    base = "https://api.spotify.com/v1/playlists/PID"
    requests = fake_urlopen(
        monkeypatch, {"name": "Mix"},
        {"items": [{"item": SONG}, {"item": None}], "next": base + "/items?offset=2"},
        {"items": [{"item": SONG}], "next": None},
    )
    name, tracks, skipped = spotify.fetch_playlist("tok", "PID")
    assert (name, [t.position for t in tracks], skipped) == ("Mix", [1, 3], 1)
    assert [r.full_url for r in requests] == [base + "?fields=name", base + "/items", base + "/items?offset=2"]
    assert all(r.get_header("Authorization") == "Bearer tok" for r in requests)
    # Unredirected, so a redirect cannot carry the token to another host.
    assert all("Authorization" not in r.headers for r in requests)


def test_fetch_playlist_never_sends_token_elsewhere(monkeypatch):
    requests = fake_urlopen(
        monkeypatch, {"name": "Mix"},
        {"items": [], "next": "https://api.spotify.com.evil.com/x"},
    )
    spotify.fetch_playlist("tok", "PID")
    assert len(requests) == 2
