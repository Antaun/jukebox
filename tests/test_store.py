from urllib.parse import parse_qs, urlsplit

import pytest

from jukebox.match import Track
from jukebox.store import bandcamp_url, itunes_match

T = Track(1, "Song & Dance", "A", "", None)


def result(title, url="https://music.apple.com/x", artist="A"):
    return {"trackName": title, "artistName": artist, "trackViewUrl": url}


def test_only_exact_result_is_linked():
    assert itunes_match(T, lambda u: {"results": [result("Song & Dance (Live)")]}) == (None, None)
    assert itunes_match(T, lambda u: {"results": [result("Song & Dance", artist="B")]}) == (None, None)
    assert itunes_match(T, lambda u: {"results": [result("Song & Dance")]}) == ("https://music.apple.com/x", None)


def test_cover_art_comes_with_an_exact_match():
    for art, kept in [("https://art/a.jpg", "https://art/a.jpg"), ("http://art/a.jpg", None)]:
        found = {**result("Song & Dance"), "artworkUrl100": art}
        assert itunes_match(T, lambda u: {"results": [found]})[1] == kept


def test_query_is_encoded():
    assert "Song+%26+Dance" in bandcamp_url(T)


def test_search_parameters():
    seen = []
    itunes_match(T, lambda u: seen.append(u) or {"results": []})
    url = urlsplit(seen[0])
    assert (url.scheme, url.netloc, url.path) == ("https", "itunes.apple.com", "/search")
    assert parse_qs(url.query) == {
        "term": ["A Song & Dance"], "media": ["music"], "entity": ["song"], "limit": ["5"]
    }


@pytest.mark.parametrize("url", ["http://music.apple.com/x", "javascript:alert(1)", None])
def test_only_https_links(url):
    good = result("Song & Dance", "https://music.apple.com/y")
    found = itunes_match(T, lambda u: {"results": [result("Song & Dance", url), good]})
    assert found == ("https://music.apple.com/y", None)


def test_incomplete_results_are_skipped():
    assert itunes_match(T, lambda u: {}) == (None, None)
    assert itunes_match(T, lambda u: {"results": [{}, {"trackName": "Song & Dance"}]}) == (None, None)


def test_search_links_carry_artist_and_title():
    from jukebox import store
    from jukebox.match import Track

    track = Track(1, "A&B #1", "Band", "", None)
    assert store.beatport_url(track) == "https://www.beatport.com/search?q=Band+A%26B+%231"
    assert store.qobuz_url(track) == "https://www.qobuz.com/us-en/search?q=Band+A%26B+%231"
    assert store.amazon_url(track) == "https://www.amazon.com/s?k=Band+A%26B+%231&i=digital-music"
