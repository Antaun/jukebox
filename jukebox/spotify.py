"""Reads a playlist's track list through the official Spotify Web API (PKCE sign-in)."""

import base64
import hashlib
import json
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from jukebox.match import Track

REDIRECT_URI = "http://127.0.0.1:8765/callback"
SCOPES = "playlist-read-private playlist-read-collaborative"
_API = "https://api.spotify.com/"
_LINK = re.compile(
    r"(?:https://open\.spotify\.com/(?:intl-[a-z-]+/)?playlist/|spotify:playlist:)"
    r"([A-Za-z0-9]{22})/?(?:\?.*)?"
)


def playlist_id(link: str) -> str:
    match = _LINK.fullmatch(link.strip())
    if not match:
        raise ValueError("not a Spotify playlist link")
    return match[1]


def auth_url(client_id: str, state: str, verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return "https://accounts.spotify.com/authorize?" + urlencode({
        "client_id": client_id,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPES,
        "state": state,
        "code_challenge_method": "S256",
        "code_challenge": base64.urlsafe_b64encode(digest).decode().rstrip("="),
    })


def _send(request: Request) -> dict:
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def _token(**fields: str) -> dict:
    # urllib sends a body as application/x-www-form-urlencoded by default.
    return _send(Request("https://accounts.spotify.com/api/token", urlencode(fields).encode()))


def exchange_code(client_id: str, code: str, verifier: str) -> tuple[str, str | None]:
    """(access token, refresh token)"""
    reply = _token(**{
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT_URI,
        "client_id": client_id,
        "code_verifier": verifier,
    })
    return reply["access_token"], reply.get("refresh_token")


def renew(client_id: str, refresh_token: str) -> tuple[str, str]:
    reply = _token(grant_type="refresh_token", refresh_token=refresh_token, client_id=client_id)
    # Spotify may or may not send a replacement refresh token.
    return reply["access_token"], reply.get("refresh_token") or refresh_token


def parse_items(entries: list[dict]) -> tuple[list[Track], int]:
    tracks = []
    for position, entry in enumerate(entries, 1):
        # "track" is the deprecated name of "item".
        item = entry.get("item", entry.get("track"))
        if (not item or entry.get("is_local") or item.get("is_local")
                or item.get("type") != "track" or not item.get("name")):
            continue
        artists = item.get("artists") or [{}]
        album = item.get("album") or {}
        images = album.get("images") or [{}]
        tracks.append(Track(position, item["name"], artists[0].get("name") or "",
                            album.get("name") or "", images[0].get("url")))
    return tracks, len(entries) - len(tracks)


def _get(token: str, url: str) -> dict:
    request = Request(url)
    # Unredirected: urllib would otherwise resend the token to a redirect's target.
    request.add_unredirected_header("Authorization", f"Bearer {token}")
    return _send(request)


def fetch_playlist(token: str, pid: str) -> tuple[str, list[Track], int]:
    base = f"{_API}v1/playlists/{pid}"
    name = _get(token, f"{base}?fields=name")["name"]
    entries, url = [], f"{base}/items"
    while url and url.startswith(_API):
        page = _get(token, url)
        entries += page["items"]
        url = page.get("next")
    return name, *parse_items(entries)
