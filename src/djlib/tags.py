"""Read audio tags with mutagen. Read only: files are opened, never saved."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from mutagen import File as MutagenFile
from mutagen import MutagenError

log = logging.getLogger(__name__)

# Tag names for each field across ID3 (MP3, WAV, AIFF), MP4 (M4A) and Vorbis (FLAC).
TAG_KEYS = {
    "artist": ("TPE1", "\xa9ART", "artist", "TPE2", "aART", "albumartist"),
    "title": ("TIT2", "\xa9nam", "title"),
    "album": ("TALB", "\xa9alb", "album"),
    "genre": ("TCON", "\xa9gen", "genre"),
    "advisory": ("rtng", "TXXX:ITUNESADVISORY", "----:com.apple.iTunes:ITUNESADVISORY", "itunesadvisory"),
}


def _first(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "text"):  # ID3 frame
        value = value.text
    if isinstance(value, list | tuple):
        if not value:
            return None
        value = value[0]
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    text = str(value).strip()
    return text or None


def read_tags(path: Path) -> dict[str, Any]:
    """Return length, bitrate, sample rate and text tags. Empty dict if unreadable."""
    try:
        audio = MutagenFile(path)
    except (MutagenError, OSError, ValueError) as exc:
        log.debug("cannot read tags from %s: %s", path, exc)
        return {}
    if audio is None:
        return {}

    info = getattr(audio, "info", None)
    result: dict[str, Any] = {
        "duration": getattr(info, "length", None),
        "bitrate": getattr(info, "bitrate", None),
        "sample_rate": getattr(info, "sample_rate", None),
    }
    tags = audio.tags
    for field, keys in TAG_KEYS.items():
        result[field] = None
        if tags is None:
            continue
        for key in keys:
            try:
                value = _first(tags.get(key))
            except (KeyError, ValueError):
                value = None
            if value:
                result[field] = value
                break
    return result
