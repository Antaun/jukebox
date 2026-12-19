"""Reads a public or unlisted playlist through the official YouTube Data API, with the user's key."""

import json
import re
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

from jukebox.match import _VERSION, Track

_API = "https://www.googleapis.com/youtube/v3/"
_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
_ID = re.compile(r"[A-Za-z0-9_-]{2,64}")
# "(Official Video)", "[Lyrics]" and the like; a bracket that names a version stays.
_NOISE = re.compile(
    r"\s*[(\[][^)\]]*\b(?:official|video|audio|lyrics?|visuali[sz]er|hd|4k|mv)\b[^)\]]*[)\]]", re.I)


def playlist_id(link: str) -> str | None:
    """The playlist id in a YouTube or YouTube Music link, else None."""
    try:
        url = urlsplit(link.strip())
    except ValueError:
        return None
    pid = parse_qs(url.query).get("list", [""])[0]
    return pid if url.scheme == "https" and url.netloc in _HOSTS and _ID.fullmatch(pid) else None


def _song(title: str, channel: str) -> tuple[str, str]:
    """(title, artist) from a video title and its channel's name."""
    if channel.endswith(" - Topic"):  # YouTube Music's own uploads: the title is just the song
        return title, channel.removesuffix(" - Topic")
    title = _NOISE.sub(lambda m: m[0] if _VERSION.search(m[0].lower()) else "", title).strip() or title
    parts = re.split(r"\s+[-–—]\s+", title, maxsplit=1)
    if len(parts) == 2:
        return parts[1], parts[0]
    return title, re.sub(r"\s*(?:VEVO|Official)$", "", channel) or channel


def parse_items(entries: list[dict]) -> tuple[list[Track], int]:
    tracks = []
    for position, entry in enumerate(entries, 1):
        snippet = entry.get("snippet") or {}
        channel = snippet.get("videoOwnerChannelTitle")  # missing on deleted and private videos
        if not channel or not snippet.get("title"):
            continue
        art = (snippet.get("thumbnails") or {}).get("medium") or {}
        tracks.append(Track(position, *_song(snippet["title"], channel), "", art.get("url")))
    return tracks, len(entries) - len(tracks)


def _get(key: str, resource: str, **query: str) -> dict:
    request = Request(f"{_API}{resource}?{urlencode(query)}")
    # A header, so the key is never part of an address. Unredirected: never resent elsewhere.
    request.add_unredirected_header("X-goog-api-key", key)
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def fetch_playlist(key: str, pid: str) -> tuple[str, list[Track], int]:
    """LookupError if the playlist is private, gone or an automatic mix."""
    found = _get(key, "playlists", part="snippet", id=pid)["items"]
    if not found:
        raise LookupError(pid)
    entries, token = [], ""
    while True:
        page = _get(key, "playlistItems", part="snippet", maxResults="50", playlistId=pid,
                    pageToken=token)
        entries += page["items"]
        token = page.get("nextPageToken")
        if not token:
            return found[0]["snippet"]["title"], *parse_items(entries)
