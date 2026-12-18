from organizer.match import Track, classify, normalize

def t(title, artist="Daft Punk"):
    return Track(1, title, artist, "", None)

def test_case_punctuation_and_feat_ignored():
    assert classify("get lucky", "DAFT PUNK", t("Get Lucky (feat. Pharrell Williams)")) == "exact"

def test_other_version_needs_check():
    assert classify("One More Time (Live)", "Daft Punk", t("One More Time")) == "check"
    assert classify("One More Time - Remix", "Daft Punk", t("One More Time")) == "check"

def test_same_title_other_artist_needs_check():
    assert classify("One More Time", "Someone Else", t("One More Time")) == "check"

def test_unrelated():
    assert classify("Aerodynamic", "Daft Punk", t("One More Time")) == "none"

def test_non_latin():
    assert normalize("夜に駆ける") != ""
    assert classify("群青", "YOASOBI", t("夜に駆ける", "YOASOBI")) == "none"

def test_empty_never_matches():
    assert classify("", "", t("???", "!!!")) == "none"

def test_version_after_unbracketed_feat_needs_check():
    assert classify("One More Time feat. Romanthony - Remix", "Daft Punk", t("One More Time")) == "check"
    assert classify("One More Time ft. Romanthony (Live)", "Daft Punk", t("One More Time")) == "check"

def test_vowel_signs_kept():
    # कि / की differ only by a combining mark
    assert normalize("कि") != normalize("की")
    assert classify("की", "A", t("कि", "A")) != "exact"

def test_version_word_inside_feat_clause_needs_check():
    for title in (
        "Song (feat. X Remix)",
        "Song (feat. X - Live)",
        "Song [ft. X Acoustic]",
        "Song feat. X-Remix",
        "Song feat. X, Live",
        "Song feat. X Remix",
        "Song ft. X Remastered",
    ):
        assert classify(title, "A", t("Song", "A")) == "check", title

def test_ft_meaning_feet_is_kept():
    assert classify("10 ft. Tall", "A", t("10 ft. Under", "A")) != "exact"
    assert classify("Six ft. Under", "A", t("Six", "A")) != "exact"
    assert classify("Twenty-One ft. Deep", "A", t("Twenty-One", "A")) != "exact"
    assert classify("Song ft. X", "A", t("Song", "A")) == "exact"
