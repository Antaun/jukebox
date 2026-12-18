import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal


@dataclass
class Track:
    position: int
    title: str
    artist: str
    album: str
    art_url: str | None


# A bracketed clause goes whole; a bare one stops at " - " or a bracket so "- Remix" survives.
# shortcut: "feat. X Remix" with no separator loses "Remix", revisit if real tags do that.
_FEAT = re.compile(
    r"[(\[]\s*(?:feat|ft)\.[^)\]]*[)\]]|\b(?:feat|ft)\..*?(?=\s[-–—]\s|[(\[]|$)"
)


def normalize(text: str) -> str:
    text = _FEAT.sub(" ", unicodedata.normalize("NFKC", text).casefold())
    # Not \W: it drops combining marks (Hindi, Thai vowels), merging different titles.
    return " ".join(
        "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in text).split()
    )


def classify(title: str, artist: str, track: Track) -> Literal["exact", "check", "none"]:
    a, b = normalize(title), normalize(track.title)
    if not a or not b:
        return "none"
    if a == b and normalize(artist) and normalize(artist) == normalize(track.artist):
        return "exact"
    if a.startswith(b) or b.startswith(a) or SequenceMatcher(None, a, b).ratio() >= 0.8:
        return "check"
    return "none"
