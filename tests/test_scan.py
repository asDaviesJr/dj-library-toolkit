import pytest

from djlib import db
from djlib.config import Rules
from djlib.scan import content_hash, is_shadow, scan_library


def _rows(db_path):
    conn = db.connect(db_path)
    rows = {r["rel_path"]: dict(r) for r in conn.execute("SELECT * FROM tracks")}
    meta = db.get_meta(conn)
    conn.close()
    return rows, meta


def test_is_shadow():
    assert is_shadow("._song.mp3")
    assert is_shadow(".DS_Store")
    assert not is_shadow("song.mp3")


def test_content_hash_reads_both_ends(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_bytes(b"x" * 100 + b"END1")
    b.write_bytes(b"x" * 100 + b"END2")
    assert content_hash(a, 104, 10) != content_hash(b, 104, 10)
    assert content_hash(a, 104, 10) == content_hash(a, 104, 10)


def test_scan_classifies_and_never_writes_to_the_library(tmp_path, make_file, fake_tags, rules):
    lib = tmp_path / "lib"
    make_file(lib, "Alpha Band - Blue Sky.mp3", size=5000)
    make_file(lib, "copy/Alpha Band - Blue Sky.mp3", size=5000)
    make_file(lib, "Sets/Year End Mix.mp3", size=100)
    make_file(lib, "y2mate.com - Night Owl - Midnight.mp3", size=100)
    make_file(lib, "._Alpha Band - Blue Sky.mp3", size=10)
    make_file(lib, "cover.jpg", size=10)
    make_file(lib, "_ARCHIVE/Old - Song.mp3", size=10)
    (lib / "link.mp3").symlink_to(lib / "Alpha Band - Blue Sky.mp3")
    fake_tags.by_name["Alpha Band - Blue Sky.mp3"] = {
        "artist": "Omega Group",
        "title": "Red Moon",
        "duration": 200.0,
        "bitrate": 320_000,
        "sample_rate": 44100,
    }
    before = sorted(p.name for p in lib.rglob("*"))

    summary = scan_library(lib, tmp_path / "out.db", rules, tag_reader=fake_tags)

    assert sorted(p.name for p in lib.rglob("*")) == before
    assert (summary.entries, summary.shadow, summary.other, summary.audio) == (7, 1, 2, 4)
    assert summary.unreadable_tags == 2
    rows, meta = _rows(tmp_path / "out.db")
    assert set(rows) == {
        "Alpha Band - Blue Sky.mp3",
        "copy/Alpha Band - Blue Sky.mp3",
        "Sets/Year End Mix.mp3",
        "y2mate.com - Night Owl - Midnight.mp3",
    }
    song = rows["Alpha Band - Blue Sky.mp3"]
    assert song["kind"] == "MAIN_SONG"
    assert song["mismatch"] == 1
    assert song["content_hash"] == rows["copy/Alpha Band - Blue Sky.mp3"]["content_hash"]
    assert rows["Sets/Year End Mix.mp3"]["kind"] == "SELF_MADE"
    assert rows["Sets/Year End Mix.mp3"]["mismatch"] == 0
    assert rows["y2mate.com - Night Owl - Midnight.mp3"]["download_hits"] == "y2mate"
    assert meta["library_root"] == str(lib.resolve())
    assert meta["scan_audio"] == "4"


def test_scan_replaces_earlier_results(tmp_path, make_file, fake_tags, rules):
    lib = tmp_path / "lib"
    make_file(lib, "A - One.mp3")
    scan_library(lib, tmp_path / "out.db", rules, tag_reader=fake_tags)
    (lib / "A - One.mp3").unlink()
    make_file(lib, "B - Two.mp3")
    scan_library(lib, tmp_path / "out.db", rules, tag_reader=fake_tags)
    rows, _ = _rows(tmp_path / "out.db")
    assert set(rows) == {"B - Two.mp3"}


def test_scan_options_skip_tags_and_hashes(tmp_path, make_file, rules):
    lib = tmp_path / "lib"
    make_file(lib, "A - One.mp3")

    def fail(_path):
        raise AssertionError("tags should not be read")

    summary = scan_library(
        lib, tmp_path / "out.db", rules, read_audio_tags=False, hash_files=False, tag_reader=fail
    )
    rows, _ = _rows(tmp_path / "out.db")
    assert summary.unreadable_tags == 0
    assert rows["A - One.mp3"]["content_hash"] is None


def test_scan_uses_rekordbox(tmp_path, make_file, fake_tags, rules):
    lib = tmp_path / "lib"
    path = make_file(lib, "A - One.mp3")
    xml = tmp_path / "rb.xml"
    xml.write_text(
        f'<DJ_PLAYLISTS><COLLECTION><TRACK Location="file://localhost{path}" PlayCount="3" Rating="51" '
        'AverageBpm="128.00" Tonality="5A"/></COLLECTION></DJ_PLAYLISTS>'
    )
    summary = scan_library(lib, tmp_path / "out.db", rules, rekordbox_xml=xml, tag_reader=fake_tags)
    rows, _ = _rows(tmp_path / "out.db")
    assert (summary.rekordbox_tracks, summary.rekordbox_matched) == (1, 1)
    assert (rows["A - One.mp3"]["play_count"], rows["A - One.mp3"]["bpm"]) == (3, "128.00")


def test_refuses_database_inside_the_library(tmp_path, make_file, rules):
    lib = tmp_path / "lib"
    make_file(lib, "A - One.mp3")
    with pytest.raises(ValueError, match="inside the folder"):
        scan_library(lib, lib / "out.db", rules)
    assert not (lib / "out.db").exists()


def test_refuses_missing_folder(tmp_path):
    with pytest.raises(ValueError, match="not a folder"):
        scan_library(tmp_path / "nope", tmp_path / "out.db", Rules())
