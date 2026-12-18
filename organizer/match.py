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


# A bracketed clause goes whole; a bare one stops at " - " or a bracket.
_FEAT = re.compile(
    r"[(\[]\s*(?:feat|ft)\.[^)\]]*[)\]]|\b(?:feat|ft)\..*?(?=\s[-–—]\s|[(\[]|$)"
)
# Words that mark a different recording; they survive even inside a removed clause.
_VERSION = re.compile(
    r"\b(?:remix|mix|edit|live|acoustic|instrumental|version|karaoke|demo|remaster(?:ed)?)\b"
)
# "10 ft." and "six ft." are feet, not a featured artist.
_FEET = re.compile(
    r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|(?:thir|four|fif|six|seven|eigh|nine)teen"
    r"|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million)([\s-]*)ft\."
)


def normalize(text: str) -> str:
    text = _FEET.sub(r"\1\2ft", unicodedata.normalize("NFKC", text).casefold())
    text = _FEAT.sub(lambda m: " " + " ".join(_VERSION.findall(m[0])) + " ", text)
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
