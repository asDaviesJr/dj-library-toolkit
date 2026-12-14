import pytest

from djlib.textnorm import (
    core_title,
    loose_norm,
    parse_artist_title,
    primary_artist,
    simple_norm,
    token_overlap,
)


def test_simple_norm():
    assert simple_norm("  Hello, World!! ") == "hello world"
    assert simple_norm(None) == ""


def test_loose_norm_drops_brackets_and_noise():
    assert loose_norm("Song (Official Video) [HD]") == "song"
    assert loose_norm("") == ""


@pytest.mark.parametrize(
    "artist",
    [
        "Main Act, Guest",
        "Main Act feat. Guest",
        "Main Act ft Guest",
        "Main Act & Guest",
        "Main Act x Guest",
        "Main Act/Guest",
        "Main Act featuring Guest",
    ],
)
def test_primary_artist_splits_credits(artist):
    assert primary_artist(artist) == "main act"


def test_primary_artist_keeps_names_that_contain_ft_or_x():
    # 'ft' and 'x' inside a word are not separators.
    assert primary_artist("Swift Lexx") == "swift lexx"
    assert primary_artist(None) == ""


def test_core_title_drops_featured_and_version_marks():
    assert core_title("Weekend (feat. Guest)") == "weekend"
    assert core_title("Weekend [ft Guest]") == "weekend"
    assert core_title("Weekend (Clean)") == "weekend"
    assert core_title("Weekend (Explicit Version)") == "weekend"
    assert core_title("Weekend (Remix)") == "weekend remix"
    assert core_title(None) == ""


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("Artist - Title.mp3", ("Artist", "Title")),
        ("01 Artist - Title.mp3", ("Artist", "Title")),
        ("13. Artist - Title.mp3", ("Artist", "Title")),
        ("y2mate.com - Artist - Title.mp3", ("Artist", "Title")),
        ("[SITE] Artist - Title.mp3", ("Artist", "Title")),
        ("Just A Title.mp3", ("", "Just A Title")),
    ],
)
def test_parse_artist_title(filename, expected):
    assert parse_artist_title(filename) == expected


def test_token_overlap():
    assert token_overlap("Blue Sky", "blue sky (official)") == 1.0
    assert token_overlap("Blue Sky", "Red Moon") == 0.0
    assert token_overlap("", "x") == 0.0
