"""The local web server: one page and a small JSON API on 127.0.0.1."""

import errno
import json
import re
import secrets
import shutil
import subprocess
import sys
import threading
import traceback
import unicodedata
import uuid
import webbrowser
from dataclasses import asdict
from difflib import SequenceMatcher
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

from jukebox import apple, files, keychain, spotify, store, youtube
from jukebox.match import Track, classify, normalize

LIMIT = 200 * 1024 * 1024
LOOKUP_EVERY = 3.0  # 20 iTunes lookups a minute
LOOKUP_BACKOFF = 60.0
PAGE = Path(__file__).parent / "static" / "index.html"
YOUTUBE_CLOSED = ("YouTube would not open that playlist. It has to be public or unlisted, "
                  "and automatic mixes can't be read.")
FONTS = {f"/fonts/{p.name}": p for p in PAGE.parent.glob("fonts/*.woff2")}
CSP = ("default-src 'self'; img-src 'self' https:; script-src 'unsafe-inline'; "
       "style-src 'unsafe-inline'; frame-ancestors 'none'")


def fetch_json(url: str) -> dict:
    with urlopen(url, timeout=20) as response:
        return json.load(response)


def _track(row: dict) -> Track:
    return Track(row["position"], row["title"], row["artist"], row["album"], row["art_url"])


def _width(state: dict) -> int:
    return state.get("width") or max(
        2, len(str(max((t["position"] for t in state["tracks"]), default=0))))


def _folder_key(name: str) -> str:
    # macOS treats names differing only in case or Unicode form as the same folder.
    return unicodedata.normalize("NFD", name).casefold()


MUSIC = Path.home() / "Music" / "Jukebox"


def data_dir(old: Path = PAGE.parents[2] / "data", home: Path | None = None) -> Path:
    """Saved playlists live outside the project, so the app and the launcher share them."""
    new = (home or Path.home()) / "Library" / "Application Support" / "Jukebox"
    if old.is_dir() and not new.exists():  # first run after the move: copy, keep the original
        temp = new.with_name("Jukebox.tmp")
        shutil.rmtree(temp, ignore_errors=True)
        shutil.copytree(old, temp, ignore=shutil.ignore_patterns("uploads"))
        temp.rename(new)
    return new


def open_folder(path: Path) -> None:
    subprocess.run(["open", str(path)], check=True)


def _confidence(kind: str, title: str, artist: str, track: Track) -> int:
    """How alike the names are, kept inside the band classify() already chose."""
    alike = sum(SequenceMatcher(None, normalize(a), normalize(b)).ratio()
                for a, b in ((title, track.title), (artist, track.artist))) / 2
    low, high = {"exact": (90, 100), "check": (60, 89)}[kind]
    return min(high, max(low, round(alike * 100)))


def _explain(error: Exception) -> str:
    code = getattr(error, "errno", None)
    if code == errno.ENOSPC:
        return "The disk is full. Free some space and try again."
    if code in (errno.EACCES, errno.EPERM, errno.EROFS):
        return "Jukebox is not allowed to write there. Check the music folder's permissions."
    return f"Something went wrong ({type(error).__name__}). Try again."


class Fail(Exception):
    def __init__(self, status: int, message: str):
        self.status, self.message = status, message


class App(ThreadingHTTPServer):
    open_browser = None  # set by the desktop window, so sign-in happens in the real browser
    keychain = saved = youtube_key = None  # see use_keychain

    def __init__(self, data_dir: Path, music_dir: Path, port: int):
        self.stopped = threading.Event()  # server_close needs it if the port is busy
        super().__init__(("127.0.0.1", port), Handler)  # first: a second copy stops here
        self.data_dir, self.music_dir = data_dir, music_dir
        self.uploads = data_dir / "uploads"
        shutil.rmtree(self.uploads, ignore_errors=True)  # unanswered matches from last run
        self.uploads.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.auth_lock = threading.Lock()
        self.filing = threading.Lock()  # one copy at a time
        self.token = self.client_id = self.login = None
        # Dropped files waiting for Sort:
        # upload_id -> {pid, position, title, artist, status, confidence, name, path}
        self.pending = {}
        self.current = None  # every launch starts on the home screen
        threading.Thread(target=self._look_up, daemon=True).start()

    def server_close(self):
        self.stopped.set()
        super().server_close()

    # Spotify sign-in. Tests leave the keychain unset, so they never touch the real one.

    def use_keychain(self, keychain) -> None:
        self.keychain, self.saved = keychain, keychain.load()
        self.youtube_key = keychain.load_key()

    def set_youtube_key(self, key: str | None) -> None:
        self.youtube_key = key
        if self.keychain:
            self.keychain.save_key(key) if key else self.keychain.delete_key()

    def remember(self, client_id: str, refresh_token: str | None) -> None:
        if self.keychain and refresh_token:
            self.saved = client_id, refresh_token
            self.keychain.save(*self.saved)

    def forget(self) -> None:
        self.token = self.saved = None
        if self.keychain:
            self.keychain.delete()

    def renew(self) -> bool:
        """A new access token from the saved sign-in. Network trouble raises and keeps it."""
        with self.auth_lock:
            if not self.saved:
                return False
            try:
                self.token, refresh_token = spotify.renew(*self.saved)
            except HTTPError as error:
                if error.code != 400:  # 400: Spotify no longer accepts it
                    raise
                self.forget()
                return False
            self.remember(self.saved[0], refresh_token)
            return True

    def fetch_playlist(self, pid: str):
        if not self.token and not self.renew():
            raise Fail(401, "Sign in with Spotify first, under Connections.")
        try:
            return spotify.fetch_playlist(self.token, pid)
        except HTTPError as error:
            if error.code != 401:
                raise
            self.token = None  # access tokens last about an hour
            if not self.renew():
                raise
            return spotify.fetch_playlist(self.token, pid)

    # Saved playlists. Callers hold self.lock.

    def load_state(self, pid: str | None) -> dict | None:
        # Spotify's id, or "yt-"/"am-" and YouTube's or Apple Music's. None can contain a path.
        if not pid or not re.fullmatch(
                r"[A-Za-z0-9]{22}|yt-[A-Za-z0-9_-]{2,64}|am-[0-9A-F]{16}", pid):
            return None
        try:
            return json.loads((self.data_dir / f"{pid}.json").read_text())
        except (OSError, ValueError):
            return None

    def save_state(self, state: dict) -> None:
        temp = self.data_dir / "state.tmp"
        temp.write_text(json.dumps(state))
        temp.replace(self.data_dir / f"{state['id']}.json")

    def state_for(self, pid: str) -> dict | None:
        """The latest copy of a playlist, whether or not it is the one on screen."""
        return self.current if self.current and self.current["id"] == pid else self.load_state(pid)

    def move_pending(self, pid: str, rows: list[dict]) -> None:
        """A waiting file belongs to a song, not a position: follow it, or unmatch it."""
        for p in self.pending.values():
            if p["pid"] != pid or p["position"] is None:
                continue
            found = [r["position"] for r in rows
                     if (r["title"], r["artist"]) == (p["title"], p["artist"])]
            if found:
                p["position"] = min(found, key=lambda n: abs(n - p["position"]))
            else:
                p.update(position=None, status="none", confidence=None)

    def folder_for(self, pid: str, name: str) -> str:
        taken = set()
        for path in self.data_dir.glob("*.json"):
            other = self.load_state(path.stem)
            if other and path.stem != pid:
                taken.add(_folder_key(other["folder"]))
        folder = base = files.safe_name(name)
        for length in (6, 22):
            if _folder_key(folder) not in taken:
                break
            folder = f"{base} ({pid[:length]})"
        return folder

    def set_playlist(self, pid: str, name: str, tracks: list[Track], skipped: int) -> None:
        old = self.load_state(pid) or {"tracks": []}
        looked_up = {(t["title"], t["artist"]): t for t in old["tracks"] if "itunes" in t}
        rows = [asdict(t) for t in tracks]
        for row in rows:
            if seen := looked_up.get((row["title"], row["artist"])):
                row["itunes"] = seen["itunes"]
                row["art_url"] = row["art_url"] or seen["art_url"]
        # A new width would rename every song and show filed ones as missing.
        width = _width(old if old["tracks"] else {"tracks": rows})
        state = {"id": pid, "name": name, "skipped": skipped, "tracks": rows, "width": width,
                 "folder": old.get("folder") or self.folder_for(pid, name)}
        self.save_state(state)
        self.current = state
        self.move_pending(pid, rows)

    def only_once(self, state: dict, row: dict) -> bool:
        """Then its file can be told by artist and title, wherever the song has moved to."""
        def key(r):
            return files.safe_name(r["artist"]).casefold(), files.safe_name(r["title"]).casefold()

        return sum(key(other) == key(row) for other in state["tracks"]) == 1

    def filed(self, state: dict, row: dict) -> str | None:
        return files.filed_name(_track(row), self.music_dir / state["folder"], _width(state),
                                self.only_once(state, row))

    def in_folder(self, state: dict, row: dict) -> bool:
        return self.filed(state, row) is not None

    def ready(self, pid: str) -> set[int]:
        """Positions that already have a file waiting for Sort."""
        return {p["position"] for p in self.pending.values()
                if p["pid"] == pid and p["status"] == "matched"}

    def playlists(self) -> list[dict]:
        # shortcut: checks every saved song on each call; cache the counts past a few dozen playlists.
        saved = filter(None, (self.state_for(p.stem) for p in self.data_dir.glob("*.json")))
        found = []
        for s in saved:
            ready = self.ready(s["id"])
            filed = {row["position"] for row in s["tracks"] if self.in_folder(s, row)}
            found.append({"id": s["id"], "name": s["name"], "total": len(s["tracks"]),
                          "have": len(filed | ready), "filed": len(filed)})
        return sorted(found, key=lambda s: s["name"].casefold())

    def view(self) -> dict:
        state = self.current
        result = {"signed_in": bool(self.token or self.saved), "playlist": None, "pending": [],
                  "playlists": self.playlists(),
                  "youtube": bool(self.youtube_key)}  # the key itself never reaches the page
        if state:
            rows = [{**row, "file": self.filed(state, row),
                     "in_folder": self.in_folder(state, row),
                     "bandcamp": store.bandcamp_url(_track(row)),
                     "beatport": store.beatport_url(_track(row)),
                     "qobuz": store.qobuz_url(_track(row)),
                     "amazon": store.amazon_url(_track(row))} for row in state["tracks"]]
            for uid, p in list(self.pending.items()):
                if p["pid"] == state["id"] and any(
                        r["in_folder"] and r["position"] == p["position"] for r in rows):
                    p["path"].unlink(missing_ok=True)
                    del self.pending[uid]
            result["playlist"] = {**state, "tracks": rows,
                                  "path": str(self.music_dir / state["folder"])}
            result["pending"] = [
                {"upload_id": uid, **{k: p[k] for k in ("position", "status", "confidence", "name")}}
                for uid, p in self.pending.items() if p["pid"] == state["id"]]
        return result

    def file(self, state: dict, position: int, path: Path) -> str:
        row = next(t for t in state["tracks"] if t["position"] == position)
        dest = files.file_track(path, _track(row), self.music_dir / state["folder"], _width(state),
                                self.only_once(state, row))
        return "filed" if dest else "already"

    def match(self, state: dict, path: Path, name: str) -> dict:
        """Remember which song a dropped file is for. Nothing is copied until Sort."""
        title, artist = files.read_tags(path, name)
        found = [(classify(title, artist, _track(row)), row) for row in state["tracks"]]
        kind = next((k for k in ("exact", "check") if any(f == k for f, _ in found)), "none")
        row, confidence = None, None
        if kind != "none":
            ready = self.ready(state["id"])
            free = [r for f, r in found
                    if f == kind and r["position"] not in ready and not self.in_folder(state, r)]
            if not free:
                return {"result": "already"}
            row = max(free, key=lambda r: SequenceMatcher(
                None, normalize(title), normalize(r["title"])).ratio())
            confidence = _confidence(kind, title, artist, _track(row))
        status = "matched" if kind == "exact" else kind
        self.pending[path.stem] = {
            "pid": state["id"], "position": row and row["position"],
            "title": row and row["title"], "artist": row and row["artist"],
            "status": status, "confidence": confidence, "name": name, "path": path}
        return {"result": status, "upload_id": path.stem}

    # Store links, one at a time in the background.

    def _look_up(self) -> None:
        failures = {}
        delay = LOOKUP_EVERY
        while not self.stopped.wait(delay):
            delay = LOOKUP_EVERY
            try:
                with self.lock:
                    state = self.current
                    todo = [t for t in state["tracks"] if "itunes" not in t] if state else []
                if not todo:
                    continue
                # Fewest failures first, so one bad song cannot hold up the rest.
                row = min(todo, key=lambda t: failures.get((state["id"], t["position"]), 0))
                key = (state["id"], row["position"])
                try:
                    url, art = store.itunes_match(_track(row), fetch_json)
                except Exception as error:  # not saved: an error is not "no match"
                    failures[key] = failures.get(key, 0) + 1
                    if isinstance(error, HTTPError) and error.code in (403, 429):
                        delay = LOOKUP_BACKOFF
                    continue
                with self.lock:
                    # A reload during the lookup replaces the dict; that one is retried.
                    if self.current is state:
                        row["itunes"] = url
                        row["art_url"] = row["art_url"] or art  # Apple Music brings none
                        self.save_state(state)
            except Exception as error:  # the thread must outlive disk errors and the like
                print(f"store lookup: {type(error).__name__}")


class Handler(BaseHTTPRequestHandler):
    server: App
    timeout = 60

    def log_message(self, *args):
        pass  # request lines carry the sign-in code

    def reply(self, status: int, body: bytes = b"", kind: str = "application/json", **headers):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, data: dict, status: int = 200):
        self.reply(status, json.dumps(data).encode())

    def redirect(self, url: str):
        self.reply(HTTPStatus.FOUND, kind="text/plain", Location=url)

    def handle_request(self, routes: dict):
        url = urlsplit(self.path)
        self.query = {k: v[0] for k, v in parse_qs(url.query).items()}
        length = self.headers.get("Content-Length", "0")
        self.unread = int(length) if length.isdecimal() else 0
        try:
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                raise Fail(403, f"Open http://127.0.0.1:{self.server.server_port}")
            if self.command == "POST" and self.headers.get("X-Jukebox") != "1":
                raise Fail(403, "Request refused.")
            if url.path not in routes:
                raise Fail(404, "Not found.")
            routes[url.path]()
        except Fail as fail:
            # Closing with the body unread can reset the connection before the reply arrives.
            while 0 < self.unread <= LIMIT and (chunk := self.rfile.read(min(self.unread, 65536))):
                self.unread -= len(chunk)
            self.send_json({"error": fail.message}, fail.status)
        except Exception as error:
            print(url.path)
            traceback.print_exc()
            self.send_json({"error": _explain(error)}, 500)

    def do_GET(self):
        self.handle_request({**dict.fromkeys(FONTS, self.font),
                             "/": self.page, "/icon.svg": self.icon, "/login": self.log_in, "/callback": self.callback,
                             "/api/playlist": self.get_playlist})

    def do_POST(self):
        self.handle_request({"/api/playlist": self.load_playlist, "/api/files": self.add_file,
                             "/api/confirm": self.confirm, "/api/file": self.file_one,
                             "/api/open-folder": self.show_folder,
                             "/api/close": self.close_playlist,
                             "/api/signout": self.sign_out,
                             "/api/youtube-key": self.youtube_key,
                             "/api/apple-playlists": self.apple_playlists,
                             "/api/apple": self.load_apple,
                             "/api/open": self.open_playlist})

    def page(self):
        self.reply(200, PAGE.read_bytes(), "text/html; charset=utf-8")

    def font(self):
        self.reply(200, FONTS[urlsplit(self.path).path].read_bytes(), "font/woff2")

    def icon(self):
        self.reply(200, PAGE.with_name("icon.svg").read_bytes(), "image/svg+xml")

    def log_in(self):
        client_id = self.query.get("client_id", "").strip()
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            raise Fail(403, "Start signing in from the app's own page.")
        if not re.fullmatch(r"[A-Za-z0-9]+", client_id):
            return self.redirect("/#bad-client")
        state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(64)
        self.server.login = (client_id, state, verifier)
        url = spotify.auth_url(client_id, state, verifier)
        if not self.server.open_browser:
            return self.redirect(url)
        self.server.open_browser(url)
        self.redirect("/#signing-in")

    def signed_in_page(self, message: str):
        self.reply(200, f"<!doctype html><title>Jukebox</title><p>{message}</p>".encode(),
                   "text/html; charset=utf-8")

    def callback(self):
        login = self.server.login
        if not login or not secrets.compare_digest(
                self.query.get("state", "").encode(), login[1].encode()):
            raise Fail(400, "That sign-in link is out of date. Go back to the app and sign in again.")
        self.server.login = None
        client_id, _, verifier = login
        try:
            self.server.token, refresh_token = spotify.exchange_code(client_id, self.query["code"],
                                                                     verifier)
        except (OSError, KeyError, ValueError):
            if self.server.open_browser:
                return self.signed_in_page("Spotify sign-in did not finish. "
                                           "Go back to Jukebox and try again.")
            return self.redirect("/#signin-failed")
        self.server.remember(client_id, refresh_token)
        if self.server.open_browser:
            return self.signed_in_page("Signed in. You can close this tab and go back to Jukebox.")
        self.redirect("/")

    def get_playlist(self):
        with self.server.lock:
            view = self.server.view()
        self.send_json(view)

    def read_json(self) -> dict:
        if self.unread > 10_000:
            raise Fail(413, "Request too large.")
        body = self.rfile.read(self.unread)
        self.unread = 0
        try:
            data = json.loads(body)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise Fail(400, "Request not understood.")
        return data

    def youtube_key(self):
        """Save the user's YouTube API key, or remove it when empty."""
        key = str(self.read_json().get("key") or "").strip()
        if key and not re.fullmatch(r"[A-Za-z0-9_-]{20,100}", key):
            raise Fail(400, "That does not look like a Google API key.")
        self.server.set_youtube_key(key or None)
        self.get_playlist()

    def ask_music(self, ask):
        try:
            return ask()
        except apple.NotAllowed:
            raise Fail(403, "Jukebox is not allowed to read Music. Turn it on in System Settings, "
                            "Privacy & Security, Automation.")
        except LookupError:
            raise Fail(404, "That playlist is no longer in Music.")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            raise Fail(502, "Could not read from Music. Open Music, then try again.")

    # POST, so only the app's own page can make macOS ask for access to Music.
    def apple_playlists(self):
        self.read_json()
        self.send_json({"playlists": self.ask_music(apple.playlists)})

    def load_apple(self):
        pid = str(self.read_json().get("id"))
        if not re.fullmatch(r"[0-9A-F]{16}", pid):
            raise Fail(400, "Request not understood.")
        name, tracks, skipped = self.ask_music(lambda: apple.fetch_playlist(pid))
        app = self.server
        with app.lock:
            app.set_playlist("am-" + pid, name, tracks, skipped)
            view = app.view()
        self.send_json(view)

    def load_youtube(self, pid: str):
        app = self.server
        if not app.youtube_key:
            raise Fail(401, "Add your YouTube API key first, under Connections.")
        try:
            name, tracks, skipped = youtube.fetch_playlist(app.youtube_key, pid)
        except HTTPError as error:
            if error.code in (400, 403):
                raise Fail(502, "YouTube refused the request. Check the API key, that YouTube "
                                "Data API v3 is turned on for it, and its daily limit.")
            if error.code == 404:
                raise Fail(502, YOUTUBE_CLOSED)
            raise Fail(502, f"YouTube returned an error ({error.code}). Try again shortly.")
        except (OSError, ValueError):
            raise Fail(502, "Could not reach YouTube. Check your connection and try again.")
        except LookupError:  # includes KeyError from an unexpected reply
            raise Fail(502, YOUTUBE_CLOSED)
        with app.lock:
            app.set_playlist("yt-" + pid, name, tracks, skipped)
            view = app.view()
        self.send_json(view)

    def load_playlist(self):
        link = str(self.read_json().get("link"))
        if pid := youtube.playlist_id(link):
            return self.load_youtube(pid)
        try:
            pid = spotify.playlist_id(link)
        except ValueError:
            raise Fail(400, "That is not a Spotify or YouTube Music playlist link. In the app, "
                            "choose Share, then Copy link.")
        app = self.server
        try:
            name, tracks, skipped = app.fetch_playlist(pid)
        except HTTPError as error:
            if error.code == 401:
                app.token = None
                raise Fail(401, "Your Spotify sign-in expired. Sign in again.")
            if error.code in (403, 404):
                raise Fail(502, "Spotify would not open that playlist. Playlists made by "
                                "Spotify itself can't be read; private ones need their "
                                "owner's sign-in.")
            raise Fail(502, f"Spotify returned an error ({error.code}). Try again shortly.")
        except (OSError, ValueError):  # URLError is an OSError
            raise Fail(502, "Could not reach Spotify. Check your connection and try again.")
        except KeyError:
            raise Fail(502, "Spotify would not open that playlist. Playlists made by "
                            "Spotify itself can't be read; private ones need their "
                            "owner's sign-in.")
        with app.lock:
            app.set_playlist(pid, name, tracks, skipped)
            view = app.view()
        self.send_json(view)

    def sign_out(self):
        self.server.forget()
        self.get_playlist()

    def close_playlist(self):
        """Back to the start screen. Saved playlists and copied files stay."""
        app = self.server
        with app.lock:
            app.current = None
            view = app.view()
        self.send_json(view)

    def open_playlist(self):
        pid = self.read_json().get("id")
        app = self.server
        with app.lock:
            state = app.load_state(pid) if isinstance(pid, str) else None
            if not state:
                raise Fail(404, "That playlist is no longer saved. Load its link again.")
            app.current = state
            view = app.view()
        self.send_json(view)

    def add_file(self):
        app = self.server
        name = self.query.get("name", "")
        suffix = Path(name).suffix.lower()
        if suffix not in files.AUDIO_SUFFIXES:
            raise Fail(415, "Only MP3, M4A, FLAC and OGG files can be added.")
        if self.unread > LIMIT:
            raise Fail(413, "That file is over 200 MB.")
        # Fixed now, so loading another playlist mid-upload cannot change the target.
        with app.lock:
            pid = app.current["id"] if app.current else None
        if not pid:
            raise Fail(409, "Load a playlist first.")
        path = app.uploads / (uuid.uuid4().hex + suffix)
        try:
            with path.open("xb") as out:
                while self.unread and (chunk := self.rfile.read(min(self.unread, 65536))):
                    out.write(chunk)
                    self.unread -= len(chunk)
            if self.unread or not path.stat().st_size:
                raise Fail(400, "The file arrived empty or incomplete.")
            with app.lock:
                answer = app.match(app.state_for(pid), path, name)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        if answer["result"] == "already":
            path.unlink()
        self.send_json(answer)

    def waiting(self, uid) -> dict:
        pending = self.server.pending.get(uid) if isinstance(uid, str) else None
        if not pending:
            raise Fail(404, "That file is no longer waiting. Add it again.")
        return pending

    def confirm(self):
        """Give a waiting file its song (Accept or Change), or drop it (position null)."""
        data = self.read_json()
        uid, position = data.get("upload_id"), data.get("position")
        app = self.server
        with app.lock:
            pending = self.waiting(uid)
            if position is None:
                del app.pending[uid]
                pending["path"].unlink(missing_ok=True)
                return self.send_json({"result": "removed"})
            state = app.state_for(pending["pid"])
            if not state:
                raise Fail(409, "Load the playlist again, then add the file.")
            row = next((r for r in state["tracks"] if r["position"] == position), None)
            # Only the song the user was shown; a tab from before a reload is refused.
            if not row or any(data.get(key) != row[key] for key in ("title", "artist")):
                raise Fail(409, "The playlist changed. Check the match again.")
            if app.in_folder(state, row):
                raise Fail(409, "That song is already in the folder.")
            for other in app.pending.values():  # one file per song
                if (other is not pending and other["status"] == "matched"
                        and (other["pid"], other["position"]) == (pending["pid"], position)):
                    other.update(position=None, status="none", confidence=None)
            if position != pending["position"]:
                pending["confidence"] = None  # the user's choice, not a guess
            pending.update(position=position, title=row["title"], artist=row["artist"],
                           status="matched")
        self.send_json({"result": "matched"})

    def file_one(self):
        """Copy, name and tag one accepted file. The page calls this once per file."""
        uid = self.read_json().get("upload_id")
        app = self.server
        with app.filing:  # not app.lock: a big copy must not freeze the page
            with app.lock:
                pending = self.waiting(uid)
                state = app.state_for(pending["pid"])
                if pending["status"] != "matched" or not state:
                    raise Fail(409, "Accept a song for that file first.")
                del app.pending[uid]  # claimed: nothing can change or remove it mid-copy
            position = pending["position"]
            try:
                result = app.file(state, position, pending["path"])
                row = next(r for r in state["tracks"] if r["position"] == position)
                name = app.filed(state, row)
            except BaseException:
                with app.lock:  # still waiting, so Sort can be pressed again
                    app.pending[uid] = pending
                    if latest := app.state_for(pending["pid"]):
                        app.move_pending(pending["pid"], latest["tracks"])
                raise
            pending["path"].unlink(missing_ok=True)
        self.send_json({"result": result, "file": name})

    def show_folder(self):
        self.read_json()  # the folder comes from the server's state, never the request
        app = self.server
        with app.lock:
            folder = app.current and app.music_dir / app.current["folder"]
        if not folder or not folder.is_dir():
            raise Fail(404, "Nothing has been filed for this playlist yet.")
        try:
            open_folder(folder)
        except (OSError, subprocess.CalledProcessError):
            raise Fail(500, f"Could not open it. The folder is {folder}")
        self.send_json({"result": "opened"})


def make_server(data_dir: Path, music_dir: Path, port: int = 8765) -> ThreadingHTTPServer:
    return App(Path(data_dir), Path(music_dir), port)


def main() -> None:
    try:
        app = make_server(data_dir(), MUSIC)
    except OSError as error:
        if error.errno != errno.EADDRINUSE:
            raise
        sys.exit("Already running, or port 8765 is busy.")
    app.use_keychain(keychain)
    url = f"http://127.0.0.1:{app.server_port}"
    print(f"Jukebox is running at {url} (Ctrl+C to stop)")
    webbrowser.open(url)
    try:
        app.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.server_close()


if __name__ == "__main__":
    main()
