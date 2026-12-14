import pytest

from djlib.rekordbox import RekordboxIndex

XML = """<?xml version="1.0" encoding="UTF-8"?>
<DJ_PLAYLISTS Version="1.0.0">
  <COLLECTION Entries="2">
    <TRACK TrackID="1" Name="Blue Sky" Artist="Alpha Band" PlayCount="7" Rating="255"
           AverageBpm="124.00" Tonality="8A" Location="file://localhost/Volumes/Music/Alpha%20Band%20-%20Blue%20Sky.mp3"/>
    <TRACK TrackID="2" Name="Red Moon" Artist="Omega Group" PlayCount="bad" Rating="102"
           Location="file://localhost/Volumes/Music/renamed.mp3"/>
    <TRACK TrackID="3" Name="No Location"/>
  </COLLECTION>
  <PLAYLISTS><NODE Name="ROOT"><NODE Name="List"><TRACK Key="1"/></NODE></NODE></PLAYLISTS>
</DJ_PLAYLISTS>
"""


@pytest.fixture
def index(tmp_path):
    path = tmp_path / "rb.xml"
    path.write_text(XML)
    return RekordboxIndex.load(path)


def test_reads_only_collection_tracks_with_a_location(index):
    assert index.count == 2


def test_match_by_file_name(index):
    record, how = index.match("alpha band - blue sky.MP3", None, None)
    assert how == "file name"
    assert (record.play_count, record.rating, record.bpm, record.key) == (7, 5, "124.00", "8A")


def test_match_by_artist_and_title(index):
    record, how = index.match("01 Omega Group - Red Moon (Official Audio).mp3", None, None)
    assert how == "artist and title"
    assert (record.play_count, record.rating) == (0, 2)


def test_no_match(index):
    assert index.match("Other - Song.mp3", "Other", "Song") == (None, "")


def test_reads_tracks_without_a_collection_element(tmp_path):
    path = tmp_path / "rb.xml"
    path.write_text('<DJ_PLAYLISTS><TRACK Location="file://localhost/a.mp3" PlayCount="1"/></DJ_PLAYLISTS>')
    assert RekordboxIndex.load(path).count == 1


def test_bad_xml_raises(tmp_path):
    path = tmp_path / "rb.xml"
    path.write_text("<DJ_PLAYLISTS><TRACK")
    with pytest.raises(ValueError, match="Cannot parse"):
        RekordboxIndex.load(path)


def test_refuses_entity_expansion(tmp_path):
    path = tmp_path / "rb.xml"
    path.write_text('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><DJ_PLAYLISTS>&a;</DJ_PLAYLISTS>')
    with pytest.raises(Exception):  # noqa: B017 - defusedxml raises its own error type
        RekordboxIndex.load(path)
