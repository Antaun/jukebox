import socket
import errno
import json
import runpy
import sys
import threading
import time
from dataclasses import asdict
from http.client import HTTPConnection
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

import pytest

import jukebox
from jukebox import apple, server, spotify, youtube
from jukebox.match import Track

PID, OTHER = "A" * 22, "B" * 22
TRACK = Track(1, "Song", "Band", "Album", None)
POST = {"X-Jukebox": "1"}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(server, "fetch_json", lambda url: {"results": []})


@pytest.fixture
def start(tmp_path):
    running = []

    def start(fresh=False):
        app = server.make_server(tmp_path / "data", tmp_path / "music", 0)
        if not fresh:  # as if the saved playlist had been clicked in the sidebar
            app.current = app.load_state(PID)
        threading.Thread(target=app.serve_forever, daemon=True).start()
        running.append(app)
        return app

    yield start
    for app in running:
        app.shutdown()
        app.server_close()


def call(app, method, path, body=None, headers=None):
    conn = HTTPConnection("127.0.0.1", app.server_port, timeout=10)
    conn.request(method, path, body, headers or {})
    response = conn.getresponse()
    data = response.read()
    conn.close()
    if response.getheader("Content-Type", "").startswith("application/json"):
        data = json.loads(data)
    return response.status, data, response.headers


def save_state(tmp_path, tracks=(TRACK,)):
    data = tmp_path / "data"
    data.mkdir(exist_ok=True)
    state = {"id": PID, "name": "Mix", "folder": "Mix", "skipped": 0,
             "tracks": [asdict(t) for t in tracks]}
    (data / f"{PID}.json").write_text(json.dumps(state))


def upload(app, name, body=b"not really audio"):
    return call(app, "POST", f"/api/files?name={name}", body, POST)


def post(app, path, payload):
    return call(app, "POST", path, json.dumps(payload), POST)


def yes(app, uid, position=1, title="Song", artist="Band"):
    return post(app, "/api/confirm",
                {"upload_id": uid, "position": position, "title": title, "artist": artist})


def sort(app, uid):
    return post(app, "/api/file", {"upload_id": uid})


def add_and_sort(app, name):
    answer = upload(app, name)[1]
    assert answer["result"] == "matched"
    assert sort(app, answer["upload_id"])[1]["result"] == "filed"


def reload_with(app, monkeypatch, *tracks):
    sign_in(app, monkeypatch)
    monkeypatch.setattr(spotify, "fetch_playlist", lambda t, pid: ("Mix", list(tracks), 0))
    assert load(app, PID)[0] == 200


def music(tmp_path):
    return [p.relative_to(tmp_path / "music").as_posix()
            for p in (tmp_path / "music").rglob("*") if p.is_file()]


def load(app, pid):
    return post(app, "/api/playlist", {"link": f"spotify:playlist:{pid}"})


def test_foreign_host_rejected(start):
    app = start()
    for host in ("evil.com", f"localhost:{app.server_port}"):
        assert call(app, "GET", "/api/playlist", headers={"Host": host})[0] == 403


def test_page_served(start):
    status, body, headers = call(start(), "GET", "/")
    assert status == 200 and b"<html" in body
    assert headers["X-Frame-Options"] == "DENY"


def test_post_needs_app_header(start):
    assert call(start(), "POST", "/api/playlist", "{}")[0] == 403


def test_non_audio_rejected(start, tmp_path):
    save_state(tmp_path)
    assert upload(start(), "a.exe")[0] == 415


def test_too_large_rejected(start, tmp_path, monkeypatch):
    save_state(tmp_path)
    monkeypatch.setattr(server, "LIMIT", 4)
    assert upload(start(), "a.mp3")[0] == 413


def test_exact_upload_filed_and_row_follows_disk(start, tmp_path):
    save_state(tmp_path)
    app = start()
    answer = upload(app, "Band%20-%20Song.mp3")[1]
    assert answer["result"] == "matched"
    assert music(tmp_path) == []  # nothing is copied until Sort
    assert upload(app, "Band%20-%20Song.mp3")[1]["result"] == "already"
    assert sort(app, answer["upload_id"])[1] == {"result": "filed", "file": "01 - Band - Song.mp3"}
    assert music(tmp_path) == ["Mix/01 - Band - Song.mp3"]
    assert call(app, "GET", "/api/playlist")[1]["playlist"]["tracks"][0]["in_folder"]
    assert upload(app, "Band%20-%20Song.mp3")[1]["result"] == "already"
    (tmp_path / "music/Mix/01 - Band - Song.mp3").unlink()
    assert not call(app, "GET", "/api/playlist")[1]["playlist"]["tracks"][0]["in_folder"]
    assert list((tmp_path / "data/uploads").iterdir()) == []


def test_uncertain_upload_waits(start, tmp_path):
    save_state(tmp_path)
    app = start()
    answer = upload(app, "Band%20-%20Song%20(Live).mp3")[1]
    assert answer["result"] == "check"
    assert music(tmp_path) == []
    state = call(app, "GET", "/api/playlist")[1]
    assert state["pending"][0]["upload_id"] == answer["upload_id"]
    assert yes(app, answer["upload_id"], position=9)[0] == 409
    assert sort(app, answer["upload_id"])[0] == 409  # not accepted yet
    assert yes(app, answer["upload_id"])[0] == 200
    assert music(tmp_path) == []
    assert sort(app, answer["upload_id"])[0] == 200
    assert music(tmp_path) == ["Mix/01 - Band - Song.mp3"]


def test_rejected_upload_is_discarded(start, tmp_path):
    save_state(tmp_path)
    app = start()
    uid = upload(app, "Band%20-%20Song%20(Live).mp3")[1]["upload_id"]
    assert post(app, "/api/confirm", {"upload_id": uid, "position": None})[0] == 200
    assert music(tmp_path) == []
    assert list((tmp_path / "data/uploads").iterdir()) == []
    assert yes(app, uid)[0] == 404


LIVE = "Band%20-%20Song%20(Live).mp3"
NEW = Track(1, "Other", "Band", "", None)
MOVED = Track(2, "Song", "Band", "Album", None)


def test_waiting_match_follows_its_song(start, tmp_path, monkeypatch):
    save_state(tmp_path)
    app = start()
    uid = upload(app, LIVE)[1]["upload_id"]
    reload_with(app, monkeypatch, NEW, MOVED)
    assert call(app, "GET", "/api/playlist")[1]["pending"][0]["position"] == 2
    # A tab from before the reload still shows position 1.
    assert yes(app, uid)[0] == 409
    assert music(tmp_path) == []
    assert yes(app, uid, position=2)[0] == 200
    assert sort(app, uid)[0] == 200
    assert music(tmp_path) == ["Mix/02 - Band - Song.mp3"]


def test_waiting_match_loses_its_place_with_its_song(start, tmp_path, monkeypatch):
    save_state(tmp_path)
    app = start()
    uid = upload(app, LIVE)[1]["upload_id"]
    reload_with(app, monkeypatch, NEW)
    waiting = call(app, "GET", "/api/playlist")[1]["pending"][0]
    assert waiting["position"] is None and waiting["status"] == "none"
    assert yes(app, uid)[0] == 409  # position 1 is another song now
    assert music(tmp_path) == []


@pytest.mark.parametrize("wrong", [{"title": "Other"}, {"artist": "Someone"}])
def test_confirm_must_name_the_offered_song(start, tmp_path, wrong):
    save_state(tmp_path)
    app = start()
    uid = upload(app, LIVE)[1]["upload_id"]
    assert yes(app, uid, **wrong)[0] == 409
    assert music(tmp_path) == []


def test_switch_during_upload_keeps_target(start, tmp_path, monkeypatch):
    save_state(tmp_path)
    app = start()
    conn = HTTPConnection("127.0.0.1", app.server_port, timeout=10)
    conn.putrequest("POST", "/api/files?name=Band%20-%20Song.mp3")
    conn.putheader("X-Jukebox", "1")
    conn.putheader("Content-Length", "8")
    conn.endheaders(b"half")
    for _ in range(500):
        if list((tmp_path / "data/uploads").iterdir()):
            break
        time.sleep(0.01)
    sign_in(app, monkeypatch)
    monkeypatch.setattr(spotify, "fetch_playlist", lambda t, pid: ("Else", [NEW], 0))
    assert load(app, OTHER)[0] == 200
    conn.send(b"rest")
    assert json.loads(conn.getresponse().read())["result"] == "matched"
    conn.close()
    uid = next((tmp_path / "data/uploads").iterdir()).stem
    assert sort(app, uid)[0] == 200
    assert music(tmp_path) == ["Mix/01 - Band - Song.mp3"]


def sign_in(app, monkeypatch):
    monkeypatch.setattr(spotify, "exchange_code", lambda *a: ("token", None))
    location = call(app, "GET", "/login?client_id=abc123")[2]["Location"]
    query = parse_qs(urlsplit(location).query)
    return call(app, "GET", f"/callback?code=c&state={query['state'][0]}")


def test_callback_checks_state(start, monkeypatch, capsys):
    app = start()
    monkeypatch.setattr(spotify, "exchange_code", lambda *a: ("token", None))
    call(app, "GET", "/login?client_id=abc123")
    assert call(app, "GET", "/callback?code=SECRET&state=wrong")[0] == 400
    assert not call(app, "GET", "/api/playlist")[1]["signed_in"]
    assert sign_in(app, monkeypatch)[0] == 302
    assert call(app, "GET", "/api/playlist")[1]["signed_in"]
    assert "SECRET" not in "".join(capsys.readouterr())


def test_verifier_length(start, monkeypatch):
    seen = []
    app = start()
    monkeypatch.setattr(spotify, "exchange_code", lambda cid, code, v: seen.append(v) or ("t", None))
    location = call(app, "GET", "/login?client_id=abc123")[2]["Location"]
    state = parse_qs(urlsplit(location).query)["state"][0]
    call(app, "GET", f"/callback?code=c&state={state}")
    assert 43 <= len(seen[0]) <= 128


def test_same_name_playlists_get_own_folders(start, tmp_path, monkeypatch):
    app = start()
    sign_in(app, monkeypatch)
    monkeypatch.setattr(spotify, "fetch_playlist", lambda t, pid: ("Mix", [TRACK], 0))
    assert load(app, PID)[1]["playlist"]["folder"] == "Mix"
    assert load(app, OTHER)[1]["playlist"]["folder"] == f"Mix ({OTHER[:6]})"
    assert load(app, PID)[1]["playlist"]["folder"] == "Mix"
    add_and_sort(app, "Band%20-%20Song.mp3")
    assert music(tmp_path) == ["Mix/01 - Band - Song.mp3"]


@pytest.mark.parametrize("error", [
    HTTPError("u", 404, "no", None, None), URLError("down"), KeyError("items")])
def test_spotify_errors_are_plain(start, monkeypatch, error):
    app = start()
    sign_in(app, monkeypatch)

    def fail(*a):
        raise error

    monkeypatch.setattr(spotify, "fetch_playlist", fail)
    status, body, _ = load(app, PID)
    assert status == 502 and "Spotify" in body["error"]
    assert "collaborate" not in body["error"]


def test_lone_surrogate_does_not_break_state(start, tmp_path):
    save_state(tmp_path, [Track(1, "Bad \ud800 name", "Band", "", None)])
    status, body, _ = call(start(), "GET", "/api/playlist")
    assert status == 200 and body["playlist"]["tracks"][0]["bandcamp"]


def test_lookup_errors_are_retried_not_saved(start, tmp_path, monkeypatch):
    save_state(tmp_path, [TRACK, Track(2, "Two", "Band", "", None)])
    calls = []

    def fetch(url):
        calls.append(url)
        if "Two" not in url and len(calls) < 4:
            raise ValueError("garbled")
        return {"results": [{"trackName": "Two", "artistName": "Band",
                             "trackViewUrl": "https://itunes/two"}]}

    monkeypatch.setattr(server, "fetch_json", fetch)
    monkeypatch.setattr(server, "LOOKUP_EVERY", 0.01)
    app = start()
    for _ in range(200):
        tracks = call(app, "GET", "/api/playlist")[1]["playlist"]["tracks"]
        if all("itunes" in t for t in tracks):
            break
        time.sleep(0.01)
    # The failing first song did not block the second, and was not saved as "no match".
    assert "Two" in calls[1]
    assert [t["itunes"] for t in tracks] == [None, "https://itunes/two"]
    assert len(calls) >= 4


def test_number_width_is_kept_when_the_playlist_grows(start, tmp_path, monkeypatch):
    save_state(tmp_path)  # saved before widths were stored
    app = start()
    add_and_sort(app, "Band%20-%20Song.mp3")
    reload_with(app, monkeypatch, TRACK, Track(100, "Other", "Band", "", None))
    assert call(app, "GET", "/api/playlist")[1]["playlist"]["tracks"][0]["in_folder"]
    add_and_sort(app, "Band%20-%20Other.mp3")
    assert "Mix/100 - Band - Other.mp3" in music(tmp_path)


def test_confirmed_song_drops_its_other_waiting_files(start, tmp_path):
    save_state(tmp_path)
    app = start()
    first = upload(app, LIVE)[1]["upload_id"]
    second = upload(app, LIVE)[1]["upload_id"]
    assert yes(app, first)[0] == 200
    assert sort(app, first)[0] == 200
    assert call(app, "GET", "/api/playlist")[1]["pending"] == []
    assert list((tmp_path / "data/uploads").iterdir()) == []
    assert yes(app, second)[0] == 404


def test_busy_port_is_a_plain_message(monkeypatch):
    def busy(*args):
        raise OSError(errno.EADDRINUSE, "Address already in use")

    monkeypatch.setattr(server, "make_server", busy)
    monkeypatch.setattr(server, "data_dir", lambda: None)  # never touch the real one
    with pytest.raises(SystemExit) as stop:
        server.main()
    assert str(stop.value) == "Already running, or port 8765 is busy."


def test_really_busy_port_raises_oserror(tmp_path):
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        with pytest.raises(OSError):
            server.make_server(tmp_path / "data", tmp_path / "music", taken.getsockname()[1])


def test_old_python_gets_a_plain_message(monkeypatch):
    monkeypatch.setattr(sys, "version_info", (3, 10, 0))
    with pytest.raises(SystemExit, match=r"3\.11 or newer"):
        runpy.run_path(jukebox.__file__)


def test_close_clears_the_screen_and_keeps_the_saved_playlist(start, tmp_path):
    save_state(tmp_path)
    app = start()
    assert call(app, "POST", "/api/close")[0] == 403  # needs the app's header
    status, view, _ = post(app, "/api/close", {})
    assert status == 200 and view["playlist"] is None
    assert (tmp_path / "data" / f"{PID}.json").exists()  # saved playlist is kept


def test_every_launch_starts_on_the_home_screen(start, tmp_path):
    save_state(tmp_path)
    view = call(start(fresh=True), "GET", "/api/playlist")[1]
    assert view["playlist"] is None and [p["name"] for p in view["playlists"]] == ["Mix"]


def test_saved_playlists_are_listed_and_can_be_reopened(start, tmp_path):
    save_state(tmp_path)
    app = start()
    upload(app, "Band%20-%20Song.mp3")
    view = call(app, "GET", "/api/playlist")[1]
    assert view["playlists"] == [{"id": PID, "name": "Mix", "have": 1, "filed": 0, "total": 1}]
    assert sort(app, view["pending"][0]["upload_id"])[0] == 200
    view = call(app, "GET", "/api/playlist")[1]
    assert view["playlists"][0]["filed"] == 1
    assert view["playlist"]["tracks"][0]["file"] == "01 - Band - Song.mp3"
    post(app, "/api/close", {})
    assert post(app, "/api/open", {"id": OTHER})[0] == 404
    assert post(app, "/api/open", {"id": "../current"})[0] == 404
    assert post(app, "/api/open", {"id": PID})[1]["playlist"]["name"] == "Mix"


def test_bundled_fonts_are_served_and_nothing_else(start):
    app = start()
    status, body, headers = call(app, "GET", "/fonts/dm-mono-latin-400-normal.woff2")
    assert status == 200 and body[:4] == b"wOF2" and headers["Content-Type"] == "font/woff2"
    assert call(app, "GET", "/fonts/../server.py")[0] == 404


def test_unmatched_file_can_be_given_a_song_and_replaces_the_earlier_one(start, tmp_path):
    save_state(tmp_path)
    app = start()
    first = upload(app, "Band%20-%20Song.mp3")[1]["upload_id"]
    other = upload(app, "mystery.mp3")[1]
    assert other["result"] == "none"
    assert yes(app, other["upload_id"])[0] == 200
    waiting = {p["upload_id"]: p for p in call(app, "GET", "/api/playlist")[1]["pending"]}
    assert waiting[other["upload_id"]]["status"] == "matched"
    assert waiting[first]["status"] == "none"  # one file per song
    assert sort(app, first)[0] == 409


def test_open_folder_opens_only_the_playlist_folder(start, tmp_path, monkeypatch):
    save_state(tmp_path)
    opened = []
    monkeypatch.setattr(server, "open_folder", opened.append)
    app = start()
    assert post(app, "/api/open-folder", {})[0] == 404  # nothing filed yet
    add_and_sort(app, "Band%20-%20Song.mp3")
    assert post(app, "/api/open-folder", {"path": "/etc"})[0] == 200
    assert opened == [tmp_path / "music" / "Mix"]


def test_desktop_sign_in_goes_through_the_browser(start, monkeypatch):
    app, opened = start(), []
    app.open_browser = opened.append
    monkeypatch.setattr(spotify, "exchange_code", lambda *a: ("token", None))
    headers = call(app, "GET", "/login?client_id=abc123")[2]
    assert headers["Location"] == "/#signing-in"
    assert opened[0].startswith("https://accounts.spotify.com/")
    state = parse_qs(urlsplit(opened[0]).query)["state"][0]
    status, body, _ = call(app, "GET", f"/callback?code=c&state={state}")
    assert status == 200 and b"go back to Jukebox" in body
    assert call(app, "GET", "/api/playlist")[1]["signed_in"]


def test_saved_playlists_are_copied_once_and_the_originals_kept(tmp_path):
    old = tmp_path / "data"
    (old / "uploads").mkdir(parents=True)
    (old / "current").write_text("first")
    (tmp_path / "home/Library/Application Support").mkdir(parents=True)
    new = server.data_dir(old, tmp_path / "home")
    assert (new / "current").read_text() == "first" and not (new / "uploads").exists()
    (old / "current").write_text("later")
    assert (server.data_dir(old, tmp_path / "home") / "current").read_text() == "first"
    assert (old / "current").exists()


def test_app_icon_is_served(start):
    status, body, headers = call(start(), "GET", "/icon.svg")
    assert status == 200 and b"<svg" in body and headers["Content-Type"] == "image/svg+xml"


class FakeKeychain:
    def __init__(self, saved=None):
        self.stored, self.key = saved, None

    def load_key(self):
        return self.key

    def save_key(self, key):
        self.key = key

    def delete_key(self):
        self.key = None

    def load(self):
        return self.stored

    def save(self, *saved):
        self.stored = saved

    def delete(self):
        self.stored = None


def test_saved_sign_in_is_renewed_and_sign_out_forgets_it(start, monkeypatch):
    app, chain = start(), FakeKeychain(("cid", "old"))
    app.use_keychain(chain)
    assert call(app, "GET", "/api/playlist")[1]["signed_in"]
    monkeypatch.setattr(spotify, "renew", lambda cid, token: ("access", "new"))

    def fetch(token, pid):
        if token == "stale":
            raise HTTPError("u", 401, "expired", {}, None)
        return "Mix", [], 0

    monkeypatch.setattr(spotify, "fetch_playlist", fetch)
    app.token = "stale"
    assert app.fetch_playlist("A" * 22)[0] == "Mix" and chain.stored == ("cid", "new")
    assert not call(app, "POST", "/api/signout", b"{}", {"X-Jukebox": "1"})[1]["signed_in"] and chain.stored is None


@pytest.mark.parametrize("status, kept", [(400, False), (500, True)])
def test_only_a_rejected_sign_in_is_thrown_away(start, monkeypatch, status, kept):
    app, chain = start(), FakeKeychain(("cid", "old"))
    app.use_keychain(chain)

    def renew(*a):
        raise HTTPError("u", status, "no", {}, None)

    monkeypatch.setattr(spotify, "renew", renew)
    try:
        assert app.renew() is False
    except HTTPError:
        pass
    assert bool(chain.stored) is kept


def test_youtube_playlist_loads_with_a_saved_key(start, monkeypatch):
    app, chain = start(fresh=True), FakeKeychain()
    app.use_keychain(chain)
    link = {"link": "https://music.youtube.com/playlist?list=PLabc"}
    assert post(app, "/api/playlist", link)[0] == 401  # no key yet
    assert post(app, "/api/youtube-key", {"key": "bad key!"})[0] == 400
    key = "k" * 39
    view = post(app, "/api/youtube-key", {"key": key})[1]
    assert chain.key == key and view["youtube"] and key not in json.dumps(view)

    monkeypatch.setattr(youtube, "fetch_playlist", lambda k, pid: ("Tube", [TRACK], 0))
    assert post(app, "/api/playlist", link)[1]["playlist"]["id"] == "yt-PLabc"
    post(app, "/api/close", {})
    assert post(app, "/api/open", {"id": "yt-PLabc"})[1]["playlist"]["name"] == "Tube"
    assert post(app, "/api/open", {"id": "yt-../x"})[0] == 404

    assert not post(app, "/api/youtube-key", {})[1]["youtube"]
    assert chain.key is None


def test_apple_music_playlist_loads(start, monkeypatch):
    app = start(fresh=True)
    pid = "0123456789ABCDEF"
    monkeypatch.setattr(apple, "playlists", lambda: [{"id": pid, "name": "Road"}])
    monkeypatch.setattr(apple, "fetch_playlist", lambda p: ("Road", [TRACK], 0))
    assert post(app, "/api/apple-playlists", {})[1]["playlists"][0]["name"] == "Road"
    assert post(app, "/api/apple", {"id": "x\" & do"})[0] == 400
    assert post(app, "/api/apple", {"id": pid})[1]["playlist"]["id"] == "am-" + pid
    post(app, "/api/close", {})
    assert post(app, "/api/open", {"id": "am-" + pid})[0] == 200

    def refused():
        raise apple.NotAllowed

    monkeypatch.setattr(apple, "playlists", refused)
    status, data, _ = post(app, "/api/apple-playlists", {})
    assert status == 403 and "Automation" in data["error"]


def test_looked_up_cover_art_is_saved_and_kept_on_reload(start, monkeypatch):
    monkeypatch.setattr(server, "LOOKUP_EVERY", 0.01)
    monkeypatch.setattr(server, "fetch_json", lambda url: {"results": [{
        "trackName": "Song", "artistName": "Band", "trackViewUrl": "https://music.apple.com/x",
        "artworkUrl100": "https://art/a.jpg"}]})
    monkeypatch.setattr(apple, "fetch_playlist", lambda pid: ("Road", [TRACK], 0))
    app, pid = start(fresh=True), "0123456789ABCDEF"
    post(app, "/api/apple", {"id": pid})

    def art():
        return call(app, "GET", "/api/playlist")[1]["playlist"]["tracks"][0]["art_url"]

    for _ in range(200):
        if art():
            break
        time.sleep(0.02)
    assert art() == "https://art/a.jpg"
    post(app, "/api/apple", {"id": pid})
    assert art() == "https://art/a.jpg"


def test_page_answers_while_a_file_is_copied_and_a_failed_copy_stays_waiting(
        start, tmp_path, monkeypatch):
    save_state(tmp_path)
    app = start()
    uid = upload(app, "Band%20-%20Song.mp3")[1]["upload_id"]
    copying, release = threading.Event(), threading.Event()

    def slow_then_full(*args):
        copying.set()
        release.wait(10)
        raise OSError(errno.ENOSPC, "full")

    monkeypatch.setattr(server.files, "file_track", slow_then_full)
    replies = []
    worker = threading.Thread(target=lambda: replies.append(sort(app, uid)))
    worker.start()
    try:
        assert copying.wait(5)
        assert call(app, "GET", "/api/playlist")[0] == 200  # would time out behind the lock
    finally:
        release.set()
        worker.join(10)
    assert replies[0][0] == 500 and "disk is full" in replies[0][1]["error"]
    assert [p["upload_id"] for p in call(app, "GET", "/api/playlist")[1]["pending"]] == [uid]


def test_filed_songs_are_still_found_after_a_reorder(start, tmp_path, monkeypatch):
    one, two = TRACK, Track(2, "Other", "Band", "Album", None)
    save_state(tmp_path, (one, two))
    app = start()
    add_and_sort(app, "Band%20-%20Song.mp3")
    swapped = Track(1, "Other", "Band", "Album", None), Track(2, "Song", "Band", "Album", None)
    reload_with(app, monkeypatch, *swapped)
    view = call(app, "GET", "/api/playlist")[1]["playlist"]["tracks"]
    assert [t["in_folder"] for t in view] == [False, True]
    assert view[1]["file"] == "01 - Band - Song.mp3"

    # The same song twice needs a file for each place.
    twice = Track(2, "Song", "Band", "Album", None), Track(3, "Song", "Band", "Album", None)
    reload_with(app, monkeypatch, *twice)
    view = call(app, "GET", "/api/playlist")[1]["playlist"]["tracks"]
    assert [t["in_folder"] for t in view] == [False, False]
