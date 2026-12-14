"""Read play counts, ratings, BPM and key from a Rekordbox collection XML export."""

from __future__ import annotations

import os
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from xml.etree.ElementTree import ParseError  # noqa: S405 - only the exception type

import defusedxml.ElementTree as SafeET

from .textnorm import loose_norm, parse_artist_title


@dataclass(frozen=True)
class RbTrack:
    play_count: int
    rating: int  # 0 to 5 stars
    bpm: str
    key: str


def _int(value: str | None) -> int:
    try:
        return int(float(value or 0))
    except ValueError:
        return 0


class RekordboxIndex:
    """Look up Rekordbox data by file name, then by artist and title."""

    def __init__(self) -> None:
        self.by_name: dict[str, RbTrack] = {}
        self.by_artist_title: dict[tuple[str, str], RbTrack] = {}
        self.count = 0

    @classmethod
    def load(cls, path: str | Path) -> RekordboxIndex:
        try:
            root = SafeET.parse(str(path)).getroot()
        except ParseError as exc:
            raise ValueError(f"Cannot parse Rekordbox XML {path}: {exc}") from exc

        index = cls()
        collection = root.find("COLLECTION")
        # Playlists also hold TRACK elements, but only as references, so read the collection.
        tracks = collection.iter("TRACK") if collection is not None else root.iter("TRACK")
        for el in tracks:
            location = el.get("Location", "")
            if not location:
                continue
            record = RbTrack(
                play_count=_int(el.get("PlayCount")),
                rating=_int(el.get("Rating")) // 51,  # Rekordbox stores 0-255, 51 per star
                bpm=el.get("AverageBpm", ""),
                key=el.get("Tonality", ""),
            )
            file_path = urllib.parse.unquote(urllib.parse.urlparse(location).path)
            index.by_name[os.path.basename(file_path).lower()] = record
            artist, name = el.get("Artist", ""), el.get("Name", "")
            if artist or name:
                index.by_artist_title[(loose_norm(artist), loose_norm(name))] = record
            index.count += 1
        return index

    def match(self, filename: str, artist: str | None, title: str | None) -> tuple[RbTrack | None, str]:
        record = self.by_name.get(filename.lower())
        if record:
            return record, "file name"
        file_artist, file_title = parse_artist_title(filename)
        key = (loose_norm(artist or file_artist), loose_norm(title or file_title))
        record = self.by_artist_title.get(key)
        if record:
            return record, "artist and title"
        return None, ""
