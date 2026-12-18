import re
import shutil
import unicodedata
from pathlib import Path

import mutagen

from organizer.match import Track

AUDIO_SUFFIXES = {".mp3", ".m4a", ".flac", ".ogg"}
# A bare number ("50 Cent") is an artist; a track number has punctuation or a leading zero,
# and "Artist - Title" must still follow it.
_TRACK_NUMBER = re.compile(r"^(?:\d{1,3}\s*[-._)]\s+|0\d\s+)(?=.+ - .)")


def safe_name(text: str) -> str:
    text = "".join(
        " " if c in "/\\:" or unicodedata.category(c) in ("Cc", "Cs") else c for c in text
    )
    text = " ".join(text.split()).lstrip(". ")
    # 100 bytes each keeps "NN - artist - title.ext" under the 255-byte file name limit.
    return text.encode()[:100].decode(errors="ignore").rstrip() or "untitled"


def read_tags(path: Path) -> tuple[str, str]:
    try:
        tags = mutagen.File(path, easy=True) or {}
    except Exception:  # damaged files raise many types; the name still works
        tags = {}
    parts = _TRACK_NUMBER.sub("", path.stem).split(" - ", 1)
    artist, title = parts if len(parts) == 2 else ("", path.stem)
    return (tags.get("title") or [title])[0], (tags.get("artist") or [artist])[0]


def _tag(path: Path, track: Track) -> None:
    audio = mutagen.File(path, easy=True)
    if audio is None:
        return
    if audio.tags is None:
        audio.add_tags()
    audio["title"] = track.title
    audio["artist"] = track.artist
    if track.album:
        audio["album"] = track.album
    audio["tracknumber"] = str(track.position)
    audio.save()


def file_track(src: Path, track: Track, folder: Path, width: int = 2) -> Path | None:
    name = f"{track.position:0{width}d} - {safe_name(track.artist)} - {safe_name(track.title)}"
    dest = folder / (name + src.suffix.lower())
    folder.mkdir(parents=True, exist_ok=True)
    if any((folder / (name + suffix)).exists() for suffix in AUDIO_SUFFIXES):
        return None
    with src.open("rb") as source:
        try:
            out = dest.open("xb")
        except FileExistsError:
            return None
        try:
            with out:
                shutil.copyfileobj(source, out)
            try:
                _tag(dest, track)
            except Exception:
                shutil.copyfile(src, dest)  # a half-written tag can damage the copy
        except BaseException:
            dest.unlink()  # a partial copy would block every retry
            raise
    return dest
