from urllib.parse import parse_qs, urlsplit

import pytest

from organizer.match import Track
from organizer.store import bandcamp_url, itunes_url

T = Track(1, "Song & Dance", "A", "", None)


def result(title, url="https://music.apple.com/x", artist="A"):
    return {"trackName": title, "artistName": artist, "trackViewUrl": url}


def test_only_exact_result_is_linked():
    assert itunes_url(T, lambda u: {"results": [result("Song & Dance (Live)")]}) is None
    assert itunes_url(T, lambda u: {"results": [result("Song & Dance", artist="B")]}) is None
    assert itunes_url(T, lambda u: {"results": [result("Song & Dance")]}) == "https://music.apple.com/x"


def test_query_is_encoded():
    assert "Song+%26+Dance" in bandcamp_url(T)


def test_search_parameters():
    seen = []
    itunes_url(T, lambda u: seen.append(u) or {"results": []})
    url = urlsplit(seen[0])
    assert (url.scheme, url.netloc, url.path) == ("https", "itunes.apple.com", "/search")
    assert parse_qs(url.query) == {
        "term": ["A Song & Dance"], "media": ["music"], "entity": ["song"], "limit": ["5"]
    }


@pytest.mark.parametrize("url", ["http://music.apple.com/x", "javascript:alert(1)", None])
def test_only_https_links(url):
    good = result("Song & Dance", "https://music.apple.com/y")
    found = itunes_url(T, lambda u: {"results": [result("Song & Dance", url), good]})
    assert found == "https://music.apple.com/y"


def test_incomplete_results_are_skipped():
    assert itunes_url(T, lambda u: {}) is None
    assert itunes_url(T, lambda u: {"results": [{}, {"trackName": "Song & Dance"}]}) is None
