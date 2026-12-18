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

def test_sharp_is_not_dropped():
    for sharp in ("C#", "C♯"):
        assert classify(f"Prelude in {sharp}", "Bach", t("Prelude in C", "Bach")) == "check"
        assert classify("Prelude in C", "Bach", t(f"Prelude in {sharp}", "Bach")) == "check"
    assert classify("Prelude in C#", "Bach", t("Prelude in C♯", "Bach")) == "exact"

def test_prefix_needs_whole_words():
    assert classify("I", "A", t("Imagine", "A")) == "none"
    assert classify("Imagine", "A", t("I", "A")) == "none"

def test_symbol_names_compare_as_written():
    assert classify("÷", "Ed Sheeran", t("÷", "Ed Sheeran")) == "exact"
    assert classify("Yadnus", "!!!", t("Yadnus", "!!!")) == "exact"
    assert classify("Yadnus", "???", t("Yadnus", "!!!")) == "check"
    assert classify("!!!!", "A", t("!!!", "A")) == "none"
    assert classify("÷", "A", t("×", "A")) == "none"
    assert classify("Song", "", t("Song", "")) == "check"
    assert classify(" ", "A", t("", "A")) == "none"

def test_latin_accents_ignored_in_artists_only():
    assert classify("Halo", "Beyonce", t("Halo", "Beyoncé")) == "exact"
    assert classify("Halo", "Beyonce\u0301", t("Halo", "Beyonce")) == "exact"
    for a, b in (("Año", "Ano"), ("Cafe\u0301", "Cafe"), ("Más", "Mas")):
        assert classify(a, "A", t(b, "A")) == "check", a
        assert classify(b, "A", t(a, "A")) == "check", a
    assert classify("Cafe\u0301", "A", t("Café", "A")) == "exact"

def test_other_scripts_keep_their_marks():
    for a, b in (("कि", "की"), ("กิน", "กีน"), ("か", "が"), ("は", "ぱ")):
        assert normalize(a) != normalize(b), a
        assert classify(a, "A", t(b, "A")) != "exact"
    assert normalize("が 한") == "が 한"
