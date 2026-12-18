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


def _strip_latin_accents(text: str) -> str:
    # Only after a Latin letter: elsewhere the marks spell a different word.
    kept, latin = [], False
    for c in unicodedata.normalize("NFD", text):
        if unicodedata.category(c) != "Mn":
            latin = unicodedata.name(c, "").startswith("LATIN")
        elif latin:
            continue
        kept.append(c)
    return unicodedata.normalize("NFC", "".join(kept))


def normalize(text: str) -> str:
    text = _FEET.sub(r"\1\2ft", unicodedata.normalize("NFKC", text).casefold())
    text = text.replace("#", " sharp ").replace("♯", " sharp ")
    text = _FEAT.sub(lambda m: " " + " ".join(_VERSION.findall(m[0])) + " ", text)
    # Not \W: it drops combining marks (Hindi, Thai vowels), merging different titles.
    return " ".join(
        "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in text).split()
    )


def _as_written(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def classify(title: str, artist: str, track: Track) -> Literal["exact", "check", "none"]:
    words, other = normalize(title).split(), normalize(track.title).split()
    # A name made only of symbols ("÷", "!!!") is compared as written.
    a = " ".join(words) or _as_written(title)
    b = " ".join(other) or _as_written(track.title)
    if not a or not b:
        return "none"
    if a == b:
        by = _strip_latin_accents(normalize(artist) or _as_written(artist))
        theirs = normalize(track.artist) or _as_written(track.artist)
        same = by and by == _strip_latin_accents(theirs)
        return "exact" if same else "check"
    if not words or not other:
        return "none"
    # Accents can change a title's meaning ("Año", "Ano"): near enough to ask, never exact.
    a, b = _strip_latin_accents(a), _strip_latin_accents(b)
    words, other = a.split(), b.split()
    n = min(len(words), len(other))
    if words[:n] == other[:n] or SequenceMatcher(None, a, b).ratio() >= 0.8:
        return "check"
    return "none"
