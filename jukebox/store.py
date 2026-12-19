from collections.abc import Callable
from urllib.parse import urlencode

from jukebox.match import Track, classify


def bandcamp_url(track: Track) -> str:
    # "replace": a lone surrogate in a track name must not raise.
    query = urlencode({"item_type": "t", "q": f"{track.artist} {track.title}"}, errors="replace")
    return f"https://bandcamp.com/search?{query}"


def _search(base: str, track: Track) -> str:
    return f"{base}?{urlencode({'q': f'{track.artist} {track.title}'}, errors='replace')}"


def beatport_url(track: Track) -> str:
    return _search("https://www.beatport.com/search", track)


def qobuz_url(track: Track) -> str:
    return _search("https://www.qobuz.com/us-en/search", track)


def amazon_url(track: Track) -> str:
    query = urlencode({"k": f"{track.artist} {track.title}", "i": "digital-music"}, errors="replace")
    return f"https://www.amazon.com/s?{query}"


def itunes_match(track: Track, fetch: Callable[[str], dict]) -> tuple[str | None, str | None]:
    """(store link, cover art) for an exact match, else (None, None)."""
    query = urlencode(
        {"term": f"{track.artist} {track.title}", "media": "music", "entity": "song", "limit": 5},
        errors="replace",
    )
    for result in fetch(f"https://itunes.apple.com/search?{query}").get("results", []):
        url = result.get("trackViewUrl") or ""
        found = classify(result.get("trackName") or "", result.get("artistName") or "", track)
        if found == "exact" and url.startswith("https://"):
            art = result.get("artworkUrl100") or ""
            return url, art if art.startswith("https://") else None
    return None, None
