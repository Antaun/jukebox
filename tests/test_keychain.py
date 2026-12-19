from jukebox import keychain


def test_a_sign_in_that_is_not_saved_is_logged_without_the_secret(monkeypatch, capsys):
    monkeypatch.setattr(keychain, "_security", lambda *a, **k: None)  # never the real Keychain
    keychain.save("cid", "bad secret")
    keychain.save("cid", "secret")
    keychain.save_key("bad secret")
    keychain.save_key("secret")
    out = capsys.readouterr().out
    assert out.count("not saved") == 4 and "secret" not in out
