import pytest

from djlib import classify
from djlib.classify import classify_explicit, classify_kind, download_hits, metadata_mismatch, score_quality
from djlib.config import Rules

MB = 1024 * 1024


@pytest.mark.parametrize(
    ("filename", "duration", "size", "kind"),
    [
        ("Artist - Song.mp3", 200, 5 * MB, classify.MAIN_SONG),
        ("Year End Mix 2026.mp3", 200, 5 * MB, classify.SELF_MADE),
        ("In Memorial Tribute.mp3", 200, 5 * MB, classify.SELF_MADE),
        ("Saturday.mp3", 20 * 60, 40 * MB, classify.SELF_MADE),
        ("Saturday.mp3", None, 80 * MB, classify.SELF_MADE),
        ("Air Horn SFX.wav", 400, 1 * MB, classify.SOUND),
        ("Crowd Loop.wav", 5, 1 * MB, classify.SOUND),
        # A song-length track with a weak effect word is still a song.
        ("Artist - Drop It.mp3", 240, 8 * MB, classify.MAIN_SONG),
        ("Crowd Loop.wav", None, 1 * MB, classify.MAIN_SONG),
        ("Summer Concert.mp3", 10 * 60, 20 * MB, classify.POSSIBLE_MIX),
        # A short 'concert' track is a normal song.
        ("Concert Song.mp3", 200, 5 * MB, classify.MAIN_SONG),
        # 'drop' inside a word does not count.
        ("Raindrops.wav", 5, 1 * MB, classify.MAIN_SONG),
    ],
)
def test_classify_kind(filename, duration, size, kind):
    assert classify_kind(filename, duration, size, Rules()).value == kind


def test_classify_kind_uses_custom_names():
    rules = Rules(self_made_terms=("dj example",))
    assert classify_kind("DJ Example - Warmup.mp3", 200, MB, rules).value == classify.SELF_MADE
    assert classify_kind("Year End Mix.mp3", 200, MB, rules).value == classify.MAIN_SONG


@pytest.mark.parametrize(
    ("ext", "bitrate", "rate", "size", "duration", "grade"),
    [
        (".flac", None, 44100, 30 * MB, 200, "Excellent"),
        (".wav", None, 8000, 1 * MB, 60, "Excellent"),
        (".mp3", 320_000, 44100, 8 * MB, 200, "Excellent"),
        (".mp3", 256_000, 44100, 7 * MB, 200, "Very Good"),
        (".mp3", 192_000, 44100, 5 * MB, 200, "Good"),
        (".mp3", 128_000, 44100, 4 * MB, 200, "Fair"),
        (".mp3", 96_000, 44100, 3 * MB, 200, "Poor"),
        # Claims 320 kbps but is a quarter of the expected size.
        (".mp3", 320_000, 44100, 2 * MB, 200, "Poor"),
        # No bitrate: worked out from size and length (about 320 kbps).
        (".mp3", None, None, 8 * MB, 200, "Excellent"),
        (".mp3", None, None, 0, None, "Unknown"),
    ],
)
def test_score_quality(ext, bitrate, rate, size, duration, grade):
    assert score_quality(ext, bitrate, rate, size, duration).value == grade


@pytest.mark.parametrize(
    ("filename", "title", "advisory", "label", "confidence"),
    [
        ("Song.m4a", None, "1", "Explicit", "High"),
        ("Song.m4a", None, "4", "Explicit", "High"),
        ("Song.m4a", None, "2", "Clean", "High"),
        ("Song (Dirty).mp3", None, None, "Explicit", "High"),
        ("Song.mp3", "Song (Explicit)", None, "Explicit", "High"),
        ("Song (Clean).mp3", None, None, "Clean", "Medium"),
        ("Song (Radio Edit).mp3", None, None, "Clean", "Medium"),
        ("Song.mp3", None, None, "Unknown", "Low"),
        ("Song.mp3", None, "0", "Unknown", "Low"),
    ],
)
def test_classify_explicit(filename, title, advisory, label, confidence):
    result = classify_explicit(filename, title, advisory)
    assert (result.value, result.confidence) == (label, confidence)


def test_download_hits():
    assert download_hits(Rules(), "y2mate.com - Song.mp3", None, "x") == ["y2mate"]
    assert download_hits(Rules(), "Song.mp3", "Artist", None) == []


def test_metadata_mismatch():
    assert metadata_mismatch("Alpha Band - Blue Sky.mp3", "Omega Group", "Red Moon") == (True, 0.0)
    assert metadata_mismatch("Alpha Band - Blue Sky.mp3", "Alpha Band", "Blue Sky") == (False, 1.0)
    assert metadata_mismatch("Blue Sky.mp3", None, None) == (False, None)
    assert metadata_mismatch("Blue Sky.mp3", "Alpha Band", None) == (False, None)
