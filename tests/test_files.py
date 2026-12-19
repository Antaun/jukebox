import errno
import os
import pathlib
import struct

import mutagen
import pytest
from mutagen.ogg import OggPage

from jukebox.files import safe_name, read_tags, file_track, is_filed
from jukebox.match import Track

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

def test_leading_track_number_is_not_the_artist(tmp_path):
    for stem, expected in [
        ("01 - Daft Punk - One More Time", ("One More Time", "Daft Punk")),
        ("01. Daft Punk - One More Time", ("One More Time", "Daft Punk")),
        ("01 Daft Punk - One More Time", ("One More Time", "Daft Punk")),
        ("99 - Luftballons", ("Luftballons", "99")),
        ("50 Cent - In da Club", ("In da Club", "50 Cent")),
    ]:
        p = tmp_path / f"{stem}.mp3"
        p.write_bytes(b"")
        assert read_tags(p) == expected, stem

def test_same_song_in_another_format_is_not_filed_twice(tmp_path):
    track = Track(1, "S", "A", "", None)
    for suffix in (".mp3", ".FLAC"):
        (tmp_path / f"in{suffix}").write_bytes(b"audio")
    assert file_track(tmp_path / "in.mp3", track, tmp_path / "list")
    assert file_track(tmp_path / "in.FLAC", track, tmp_path / "list") is None
    assert [p.name for p in (tmp_path / "list").iterdir()] == ["01 - A - S.mp3"]

def _atom(name, data):
    return struct.pack(">I4s", 8 + len(data), name) + data

def _m4a():
    header = bytes(12) + struct.pack(">II", 44100, 44100) + bytes(4)
    handler = _atom(b"hdlr", bytes(8) + b"soun" + bytes(13))
    trak = _atom(b"trak", _atom(b"mdia", _atom(b"mdhd", header) + handler))
    return (_atom(b"ftyp", b"M4A " + bytes(4) + b"M4A mp42isom")
            + _atom(b"moov", trak) + _atom(b"mdat", b"SOUND" * 20))

def _ogg():
    ident = b"\x01vorbis" + struct.pack("<IBIiiiBB", 0, 1, 44100, 0, 128000, 0, 0xB8, 1)
    comment = b"\x03vorbis" + struct.pack("<I", 4) + b"test" + struct.pack("<I", 0) + b"\x01"
    data = b""
    for i, packets in enumerate([[ident], [comment, b"\x05vorbis" + bytes(20)], [b"SOUND" * 20]]):
        page = OggPage()
        page.serial, page.sequence, page.packets = 1, i, packets
        page.first, page.last, page.position = i == 0, i == 2, 44100 if i == 2 else 0
        data += page.write()
    return data

@pytest.mark.parametrize("suffix, make", [(".m4a", _m4a), (".ogg", _ogg)])
def test_m4a_and_ogg_copies_are_tagged(tmp_path, suffix, make):
    src = tmp_path / f"in{suffix}"
    src.write_bytes(make())
    out = file_track(src, Track(7, "Song", "Bänd", "LP", None), tmp_path / "list")
    tags = mutagen.File(out, easy=True)
    assert [tags[k] for k in ("title", "artist", "album", "tracknumber")] == [
        ["Song"], ["Bänd"], ["LP"], ["7"]]
    assert b"SOUND" * 20 in out.read_bytes()
    assert src.read_bytes() == make()

def test_killed_copy_is_not_filed_and_does_not_block_a_retry(tmp_path, monkeypatch):
    class Killed(BaseException):
        pass

    def die(source, out):
        out.write(b"au")
        out.flush()
        # What a killed daemon thread leaves behind: no cleanup runs.
        monkeypatch.setattr(pathlib.Path, "unlink", lambda *a, **k: None)
        raise Killed

    src, track, folder = tmp_path / "in.mp3", Track(1, "S", "A", "", None), tmp_path / "list"
    src.write_bytes(b"audio")
    with monkeypatch.context() as m:
        m.setattr("shutil.copyfileobj", die)
        with pytest.raises(Killed):
            file_track(src, track, folder)
    monkeypatch.undo()
    assert not is_filed(track, folder)
    assert file_track(src, track, folder).read_bytes() == b"audio"
    assert [p.name for p in folder.iterdir()] == ["01 - A - S.mp3"]

def test_leftover_part_linked_to_a_finished_file_cannot_truncate_it(tmp_path):
    src, folder = tmp_path / "in.mp3", tmp_path / "list"
    src.write_bytes(b"audio")
    out = file_track(src, Track(1, "S", "A", "", None), folder)
    part = folder / ".01 - A - S.part.mp3"
    os.link(out, part)  # stopped between linking and removing the part
    out.rename(folder / "kept")
    src.write_bytes(b"newer")
    file_track(src, Track(1, "S", "A", "", None), folder)
    assert (folder / "kept").read_bytes() == b"audio"


def test_files_without_hard_links_and_still_never_overwrites(tmp_path, monkeypatch):
    def no_links(*args):
        raise OSError(errno.ENOTSUP, "no hard links")

    monkeypatch.setattr(os, "link", no_links)
    source = tmp_path / "in.mp3"
    source.write_bytes(b"new")
    track, folder = Track(1, "Song", "Band", "", None), tmp_path / "out"
    dest = file_track(source, track, folder)
    assert dest.read_bytes() == b"new"
    assert [p.name for p in folder.iterdir()] == [dest.name]  # no part file left

    dest.write_bytes(b"old")
    assert file_track(source, track, folder) is None
    assert dest.read_bytes() == b"old"
