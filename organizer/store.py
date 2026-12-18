from collections.abc import Callable
from urllib.parse import urlencode

from organizer.match import Track, classify


def bandcamp_url(track: Track) -> str:
    # "replace": a lone surrogate in a track name must not raise.
    query = urlencode({"item_type": "t", "q": f"{track.artist} {track.title}"}, errors="replace")
    return f"https://bandcamp.com/search?{query}"


def itunes_url(track: Track, fetch: Callable[[str], dict]) -> str | None:
    query = urlencode(
        {"term": f"{track.artist} {track.title}", "media": "music", "entity": "song", "limit": 5},
        errors="replace",
    )
    for result in fetch(f"https://itunes.apple.com/search?{query}").get("results", []):
        url = result.get("trackViewUrl") or ""
        found = classify(result.get("trackName") or "", result.get("artistName") or "", track)
        if found == "exact" and url.startswith("https://"):
            return url
    return None
