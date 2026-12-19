import os
import re
import shutil
import unicodedata
from pathlib import Path

import mutagen

from jukebox.match import Track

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


def read_tags(path: Path, name: str | None = None) -> tuple[str, str]:
    """Title and artist from the tags, else from the file name (`name` if stored under another)."""
    try:
        tags = mutagen.File(path, easy=True) or {}
    except Exception:  # damaged files raise many types; the name still works
        tags = {}
    stem = Path(name or path).stem
    parts = _TRACK_NUMBER.sub("", stem).split(" - ", 1)
    artist, title = parts if len(parts) == 2 else ("", stem)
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


def _track_name(track: Track, width: int) -> str:
    return f"{track.position:0{width}d} - {safe_name(track.artist)} - {safe_name(track.title)}"


def filed_name(track: Track, folder: Path, width: int = 2, moved: bool = False) -> str | None:
    """The song's file in the folder. `moved` also accepts one numbered for an earlier position."""
    name = _track_name(track, width)
    found = next((name + suffix for suffix in sorted(AUDIO_SUFFIXES)
                  if (folder / (name + suffix)).is_file()), None)
    if found or not moved:
        return found
    types = "|".join(re.escape(suffix) for suffix in AUDIO_SUFFIXES)
    pattern = re.compile(
        r"\d+" + re.escape(name[name.index(" - "):]) + f"(?:{types})", re.IGNORECASE)
    try:  # shortcut: lists the folder once per missing song; index it if playlists reach thousands
        names = sorted(os.listdir(folder))
    except OSError:
        return None
    return next((n for n in names if pattern.fullmatch(n)), None)


def is_filed(track: Track, folder: Path, width: int = 2, moved: bool = False) -> bool:
    return filed_name(track, folder, width, moved) is not None


def file_track(src: Path, track: Track, folder: Path, width: int = 2,
               moved: bool = False) -> Path | None:
    name = _track_name(track, width)
    dest = folder / (name + src.suffix.lower())
    folder.mkdir(parents=True, exist_ok=True)
    if is_filed(track, folder, width, moved):
        return None
    # Hidden and not a final name, so a copy cut short is never taken for a filed song.
    part = folder / f".{name}.part{src.suffix.lower()}"  # mutagen needs the real suffix
    part.unlink(missing_ok=True)  # may be linked to a finished file: never write into it
    try:
        with src.open("rb") as source, part.open("xb") as out:
            shutil.copyfileobj(source, out)
        try:
            _tag(part, track)
        except Exception:
            shutil.copyfile(src, part)  # a half-written tag can damage the copy
        try:
            os.link(part, dest)  # unlike rename, refuses to overwrite
        except FileExistsError:
            return None
        except OSError:  # no hard links here (exFAT, many network shares)
            # shortcut: another program creating this exact name between these two lines
            # would be overwritten; renamex_np would close that, but needs ctypes.
            if dest.exists():
                return None
            part.rename(dest)
    finally:
        part.unlink(missing_ok=True)
    return dest
