# Playlist Organizer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A local web page that reads a Spotify playlist, links each song to a store, and files the audio you already have or buy into a matching folder.

**Architecture:** One Python process on `127.0.0.1` serves one static page and a small JSON API. Matching, filing, Spotify and store lookups are separate modules with no web code, so each is tested alone.

**Tech Stack:** Python 3.11+, `http.server`, `urllib`, `mutagen`, `pytest` (development only), plain HTML/CSS/JS.

**Spec:** `playlist-organizer-design.md`

## Global Constraints

- No downloading or extracting audio from streaming services or video sites.
- Runtime dependency: `mutagen` only.
- Server binds `127.0.0.1:8765` only.
- Files are copied, never moved or overwritten. Only copies are tagged.
- An uncertain match is never filed without the user's yes.
- Output: `~/Music/Playlist Organizer/<playlist>/01 - Artist - Title.ext`.
- Song and playlist names are untrusted: sanitised in file names, shown with `textContent` only.
- Sign-in tokens stay in memory and are never logged.
- At most 20 iTunes lookups a minute; results are saved.

## Review Focus

1. Non-Latin titles must not normalise to empty text and match everything (Task 1).
2. A live version or remix must be "check", not filed as the original (Task 1).
3. Names with `/`, `..` or 300 characters must stay inside the playlist folder (Task 2).
4. Dropping the same song twice must not overwrite the first copy (Task 2).
5. Playlists with removed, local or podcast entries must load, skipping those (Task 3).

---

### Task 1: Matching

**Files:** Create `organizer/__init__.py`, `organizer/match.py`, `tests/test_match.py`, `requirements.txt`, `.gitignore` (`data/`, `.venv/`, `__pycache__/`)

**Interfaces — Produces:**
- `Track(position: int, title: str, artist: str, album: str, art_url: str | None)`, a dataclass
- `normalize(text: str) -> str`
- `classify(title: str, artist: str, track: Track) -> Literal["exact", "check", "none"]`

- [ ] **Step 1:** `git init`, create `.venv`, install `mutagen pytest`.
- [ ] **Step 2: Write the failing tests**

```python
from organizer.match import Track, classify, normalize

def t(title, artist="Daft Punk"):
    return Track(1, title, artist, "", None)

def test_case_punctuation_and_feat_ignored():
    assert classify("get lucky", "DAFT PUNK", t("Get Lucky (feat. Pharrell Williams)")) == "exact"

def test_other_version_needs_check():
    assert classify("One More Time (Live)", "Daft Punk", t("One More Time")) == "check"
    assert classify("One More Time - Remix", "Daft Punk", t("One More Time")) == "check"

def test_same_title_other_artist_needs_check():
    assert classify("One More Time", "Someone Else", t("One More Time")) == "check"

def test_unrelated():
    assert classify("Aerodynamic", "Daft Punk", t("One More Time")) == "none"

def test_non_latin():
    assert normalize("夜に駆ける") != ""
    assert classify("群青", "YOASOBI", t("夜に駆ける", "YOASOBI")) == "none"

def test_empty_never_matches():
    assert classify("", "", t("???", "!!!")) == "none"
```

- [ ] **Step 3:** Run `.venv/bin/python -m pytest tests/test_match.py`. Expected: FAIL, module not found.
- [ ] **Step 4:** Implement. `normalize`: NFKC, casefold, drop `feat./ft.` clauses, turn non-alphanumerics (Unicode-aware) into single spaces. `exact` needs equal non-empty title and artist. `check` is an equal title, one title starting with the other, or `difflib` ratio ≥ 0.8.
- [ ] **Step 5:** Run again. Expected: PASS. Commit `add song matching`.

### Task 2: Filing

**Files:** Create `organizer/files.py`, `tests/test_files.py`

**Interfaces — Consumes:** `Track`. **Produces:**
- `safe_name(text: str) -> str`
- `read_tags(path: Path) -> tuple[str, str]` (title, artist)
- `file_track(src: Path, track: Track, folder: Path, width: int = 2) -> Path | None` (None if the destination exists)
- `AUDIO_SUFFIXES = {".mp3", ".m4a", ".flac", ".ogg"}`

- [ ] **Step 1: Write the failing tests**

```python
from organizer.files import safe_name, read_tags, file_track
from organizer.match import Track

def test_safe_name():
    for bad in ["../../etc/passwd", "a/b\\c", "..", "", "x" * 300]:
        name = safe_name(bad)
        assert name and "/" not in name and "\\" not in name
        assert not name.startswith(".") and len(name.encode()) <= 100

def test_copies_and_never_overwrites(tmp_path):
    src = tmp_path / "in.mp3"
    src.write_bytes(b"\xff\xfb\x90\x00" * 100)
    track = Track(3, "Song", "AC/DC", "", None)
    out = file_track(src, track, tmp_path / "list")
    assert out.name == "03 - AC DC - Song.mp3"
    first = out.read_bytes()
    assert file_track(src, track, tmp_path / "list") is None
    assert out.read_bytes() == first
    assert src.read_bytes() == b"\xff\xfb\x90\x00" * 100

def test_untagged_file_uses_its_name(tmp_path):
    p = tmp_path / "Daft Punk - One More Time.mp3"
    p.write_bytes(b"")
    assert read_tags(p) == ("One More Time", "Daft Punk")
```

- [ ] **Step 2:** Run `.venv/bin/python -m pytest tests/test_files.py`. Expected: FAIL.
- [ ] **Step 3:** Implement. Cap `safe_name` by UTF-8 bytes; fall back to `untitled`. Create the destination with mode `xb`. Tag the copy with `mutagen.File(path, easy=True)` (title, artist, album, tracknumber); if tagging fails, keep the untagged copy. `read_tags` falls back to `Artist - Title` from the file name.
- [ ] **Step 4:** Run again. Expected: PASS. Commit `add file naming and filing`.

### Task 3: Spotify playlist

**Files:** Create `organizer/spotify.py`, `tests/test_spotify.py`

**Interfaces — Produces:**
- `playlist_id(link: str) -> str` (raises `ValueError`)
- `auth_url(client_id: str, state: str, verifier: str) -> str`
- `exchange_code(client_id: str, code: str, verifier: str) -> str` (access token)
- `parse_items(entries: list[dict]) -> tuple[list[Track], int]` (tracks, skipped count)
- `fetch_playlist(token: str, pid: str) -> tuple[str, list[Track], int]` (name, tracks, skipped)

- [ ] **Step 1: Write the failing tests**

```python
import pytest
from organizer.spotify import playlist_id, parse_items

def test_playlist_id():
    pid = "37i9dQZF1DXcBWIGoYBM5M"
    assert playlist_id(f"https://open.spotify.com/playlist/{pid}?si=abc") == pid
    assert playlist_id(f"spotify:playlist:{pid}") == pid
    for bad in ["https://evil.com/playlist/" + pid, "https://open.spotify.com/album/" + pid, ""]:
        with pytest.raises(ValueError):
            playlist_id(bad)

def test_parse_skips_unusable_entries():
    song = {"type": "track", "name": "Song", "artists": [{"name": "A"}],
            "album": {"name": "Al", "images": []}}
    tracks, skipped = parse_items([
        {"item": song}, {"item": None}, {"is_local": True, "item": song},
        {"item": {**song, "type": "episode"}}, {"track": song},
    ])
    assert [x.position for x in tracks] == [1, 5]
    assert skipped == 3
```

- [ ] **Step 2:** Run `.venv/bin/python -m pytest tests/test_spotify.py`. Expected: FAIL.
- [ ] **Step 3:** Check the current authorization-code-with-PKCE and playlist items pages on developer.spotify.com, then implement. Redirect URI `http://127.0.0.1:8765/callback`; scopes `playlist-read-private playlist-read-collaborative`; `GET /v1/playlists/{id}/items`, following `next` only when it starts with `https://api.spotify.com/`.
- [ ] **Step 4:** Run again. Expected: PASS. Commit `add spotify playlist reading`.

### Task 4: Store links

**Files:** Create `organizer/store.py`, `tests/test_store.py`

**Interfaces — Consumes:** `Track`, `classify`. **Produces:**
- `bandcamp_url(track: Track) -> str`
- `itunes_url(track: Track, fetch: Callable[[str], dict]) -> str | None`

- [ ] **Step 1: Write the failing tests**

```python
from organizer.match import Track
from organizer.store import bandcamp_url, itunes_url

T = Track(1, "Song & Dance", "A", "", None)

def result(title):
    return {"trackName": title, "artistName": "A", "trackViewUrl": "https://music.apple.com/x"}

def test_only_exact_result_is_linked():
    assert itunes_url(T, lambda u: {"results": [result("Song & Dance (Live)")]}) is None
    assert itunes_url(T, lambda u: {"results": [result("Song & Dance")]}) == "https://music.apple.com/x"

def test_query_is_encoded():
    assert "Song+%26+Dance" in bandcamp_url(T)
```

- [ ] **Step 2:** Run `.venv/bin/python -m pytest tests/test_store.py`. Expected: FAIL.
- [ ] **Step 3:** Implement with `urlencode`. Search `https://itunes.apple.com/search` with `media=music&entity=song&limit=5`. Accept only `https://` store links. Bandcamp: `https://bandcamp.com/search?item_type=t&q=…`.
- [ ] **Step 4:** Run again. Expected: PASS. Commit `add store links`.

### Task 5: Server, page and setup notes

**Files:** Create `organizer/server.py`, `organizer/static/index.html`, `tests/test_server.py`, `README.md`

**Interfaces — Consumes:** Tasks 1–4. **Produces:** `make_server(data_dir: Path, music_dir: Path, port: int = 8765) -> ThreadingHTTPServer`; `python -m organizer.server` runs it.

API: `GET /`, `GET /login?client_id=`, `GET /callback`, `GET /api/playlist` (current state), `POST /api/playlist` `{link}`, `POST /api/files?name=` (raw body, 200 MB limit), `POST /api/confirm` `{upload_id, position}` (position `null` rejects).

- [ ] **Step 1: Write the failing tests.** Start the server on port 0 in a thread, with temporary folders.
  - `test_foreign_host_rejected`: `Host: evil.com` gets 403.
  - `test_post_needs_app_header`: POST without `X-Organizer: 1` gets 403.
  - `test_non_audio_rejected`: uploading `a.exe` gets 415.
  - `test_uncertain_upload_waits`: with a one-track playlist saved in state, a `(Live)` file returns `"check"` and the music folder stays empty until `/api/confirm`.
- [ ] **Step 2:** Run `.venv/bin/python -m pytest tests/test_server.py`. Expected: FAIL.
- [ ] **Step 3:** Implement the server. Verify `state` on the callback. Save playlist state as `data/<playlist_id>.json`. Keep uploads in `data/uploads/` under server-chosen names until filed or rejected. A background thread looks up one iTunes link every 3 seconds, waiting 60 seconds after a 403 or 429.
- [ ] **Step 4:** Run `.venv/bin/python -m pytest`. Expected: all PASS.
- [ ] **Step 5:** Build the page as sketched in the design: client ID and Sign in, link box, "N songs · M in folder" (plus any skipped count), rows with artwork (In folder / Buy / Check this match with Yes and No), drop zone and a file picker button. Show errors in plain words; keyboard-usable; light and dark.
- [ ] **Step 6:** Write `README.md`: create the Spotify app, add the redirect URI, Premium requirement, install, run.
- [ ] **Step 7:** Run the app, load a real playlist (user signs in), drop one owned file, and confirm the copy appears under `~/Music/Playlist Organizer/`. Commit `add web page and server`.
