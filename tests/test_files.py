import mutagen
import pytest

from organizer.files import safe_name, read_tags, file_track
from organizer.match import Track

def test_safe_name():
    for bad in ["../../etc/passwd", "a/b\\c", "..", "", "x" * 300, "é" * 300, "a\0b\n", "\ud800"]:
        name = safe_name(bad)
        assert name and "/" not in name and "\\" not in name and "\0" not in name
        assert not name.startswith(".") and len(name.encode()) <= 100

def test_copies_and_never_overwrites(tmp_path):
    src = tmp_path / "in.mp3"
    src.write_bytes(b"\xff\xfb\x90\x00" * 100)
    track = Track(3, "Song", "AC/DC", "", None)
    out = file_track(src, track, tmp_path / "list")
    assert out.name == "03 - AC DC - Song.mp3"
    first = out.read_bytes()
    assert file_track(src, track, tmp_path / "list") is None
    assert out.read_bytes() == first
    assert src.read_bytes() == b"\xff\xfb\x90\x00" * 100

def test_untagged_file_uses_its_name(tmp_path):
    p = tmp_path / "Daft Punk - One More Time.mp3"
    p.write_bytes(b"")
    assert read_tags(p) == ("One More Time", "Daft Punk")

def test_only_the_copy_is_tagged(tmp_path):
    src = tmp_path / "in.mp3"
    audio = (b"\xff\xfb\x90\x00" + b"\0" * 413) * 10
    src.write_bytes(audio)
    out = file_track(src, Track(7, "Song", "Band", "LP", None), tmp_path / "list", width=3)
    assert out.name == "007 - Band - Song.mp3"
    assert read_tags(out) == ("Song", "Band")
    tags = mutagen.File(out, easy=True)
    assert (tags["album"], tags["tracknumber"]) == (["LP"], ["7"])
    assert src.read_bytes() == audio

def test_failed_tagging_keeps_an_intact_copy(tmp_path, monkeypatch):
    def broken(path, **kwargs):
        path.write_bytes(b"half")
        raise OSError("disk full")
    src = tmp_path / "in.mp3"
    src.write_bytes(b"audio")
    monkeypatch.setattr(mutagen, "File", broken)
    out = file_track(src, Track(1, "S", "A", "", None), tmp_path / "list")
    assert out.read_bytes() == b"audio"

def test_failed_copy_leaves_nothing_behind(tmp_path, monkeypatch):
    def broken(*args):
        raise OSError("disk full")
    src = tmp_path / "in.mp3"
    src.write_bytes(b"audio")
    monkeypatch.setattr("shutil.copyfileobj", broken)
    with pytest.raises(OSError):
        file_track(src, Track(1, "S", "A", "", None), tmp_path / "list")
    assert list((tmp_path / "list").iterdir()) == []
