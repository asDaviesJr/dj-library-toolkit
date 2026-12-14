"""Rules that label each audio file. All functions are pure and do no I/O."""

from __future__ import annotations

import re
from typing import NamedTuple

from .config import Rules
from .textnorm import parse_artist_title, token_overlap

AUDIO_EXTS = frozenset(
    {".mp3", ".m4a", ".flac", ".wav", ".aiff", ".aif", ".aifc", ".aac", ".ogg", ".opus", ".alac"}
)
LOSSLESS_EXTS = frozenset({".flac", ".wav", ".aiff", ".aif", ".aifc", ".alac"})

MAIN_SONG = "MAIN_SONG"
SELF_MADE = "SELF_MADE"
SOUND = "SOUND"
POSSIBLE_MIX = "POSSIBLE_MIX"

QUALITY_ORDER = ("Excellent", "Very Good", "Good", "Fair", "Poor", "Unknown")

_EXPLICIT_MARKERS = (r"\bexplicit\b", r"\bdirty\b", r"\buncut\b")
_CLEAN_MARKERS = (r"\bclean\b", r"\bradio edit\b", r"\bradio version\b")


class Label(NamedTuple):
    value: str
    reason: str


class ExplicitLabel(NamedTuple):
    value: str  # Clean, Explicit or Unknown
    confidence: str  # High, Medium or Low
    evidence: str


def _has_word(term: str, text: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", text) is not None


def classify_kind(filename: str, duration: float | None, size: int, rules: Rules) -> Label:
    """Label a file as a main song, your own recording, a sound effect or a possible mix.

    Length matters more than words: a four-minute song called 'Drop It' is a song,
    and a remix released as a single is a song unless it is longer than a set.
    """
    low = filename.lower()
    seconds = duration if duration and duration > 0 else None

    for term in rules.self_made_terms:
        if term in low:
            return Label(SELF_MADE, f"name contains '{term}'")
    for term in rules.personal_event_terms:
        if term in low:
            return Label(SELF_MADE, f"personal event name '{term}'")

    if seconds is not None and seconds >= rules.mix_minutes * 60:
        return Label(SELF_MADE, f"{seconds / 60:.0f} min long (set length)")
    if seconds is None and size >= rules.mix_size_mb * 1024 * 1024:
        return Label(SELF_MADE, "large file with no length; likely a set")

    for term in rules.sound_name_terms:
        if _has_word(term, low):
            return Label(SOUND, f"named effect '{term}'")
    for term in rules.sound_weak_terms:
        if _has_word(term, low):
            if seconds is not None and seconds <= rules.sound_max_seconds:
                return Label(SOUND, f"short clip ({seconds:.0f}s) with '{term}'")
            break

    if seconds is not None and seconds >= rules.possible_mix_minutes * 60:
        for term in rules.ambiguous_mix_terms:
            if term in low:
                return Label(POSSIBLE_MIX, f"{seconds / 60:.0f} min with '{term}'; review")

    return Label(MAIN_SONG, "song")


def score_quality(
    ext: str,
    bitrate: int | None,
    sample_rate: int | None,
    size: int,
    duration: float | None,
) -> Label:
    """Grade audio quality from format, bitrate and file size."""
    ext = ext.lower()
    if ext in LOSSLESS_EXTS:
        if sample_rate and sample_rate >= 44100:
            return Label("Excellent", f"lossless {sample_rate / 1000:.1f} kHz")
        return Label("Excellent", "lossless")

    kbps = bitrate / 1000 if bitrate else None
    if kbps and duration and duration > 0 and size:
        expected_bytes = kbps * 1000 / 8 * duration
        if size < 0.5 * expected_bytes:
            return Label("Poor", f"claims {kbps:.0f} kbps but the file is too small")
    if kbps is None and duration and duration > 0 and size:
        kbps = size * 8 / duration / 1000
    if kbps is None:
        return Label("Unknown", "no bitrate or length")
    for floor, grade in ((320, "Excellent"), (256, "Very Good"), (192, "Good"), (128, "Fair")):
        if kbps >= floor:
            return Label(grade, f"{kbps:.0f} kbps")
    return Label("Poor", f"{kbps:.0f} kbps")


def classify_explicit(filename: str, title: str | None, advisory: str | None) -> ExplicitLabel:
    """Clean, Explicit or Unknown. Says Unknown rather than guess."""
    if advisory is not None:
        flag = str(advisory).strip().lower()
        if flag in ("1", "4", "true") or "explicit" in flag:
            return ExplicitLabel("Explicit", "High", "advisory tag says explicit")
        if flag in ("2", "clean"):
            return ExplicitLabel("Clean", "High", "advisory tag says clean")

    text = f"{filename} {title or ''}".lower()
    for pattern in _EXPLICIT_MARKERS:
        if re.search(pattern, text):
            return ExplicitLabel("Explicit", "High", f"name matches {pattern}")
    for pattern in _CLEAN_MARKERS:
        if re.search(pattern, text):
            return ExplicitLabel("Clean", "Medium", f"name matches {pattern}")
    return ExplicitLabel("Unknown", "Low", "no evidence")


def download_hits(rules: Rules, *fields: str | None) -> list[str]:
    """Download-site or converter names found in the file name or tags."""
    text = " ".join(f for f in fields if f).lower()
    return [term for term in rules.download_terms if term in text]


def metadata_mismatch(
    filename: str, tag_artist: str | None, tag_title: str | None
) -> tuple[bool, float | None]:
    """True when the tags and the file name seem to describe different songs."""
    file_artist, file_title = parse_artist_title(filename)
    if not (tag_title or tag_artist) or not (file_title or file_artist):
        return False, None
    scores = []
    if tag_title and file_title:
        scores.append(token_overlap(tag_title, file_title))
    if tag_artist and file_artist:
        scores.append(token_overlap(tag_artist, file_artist))
    if not scores:
        return False, None
    average = round(sum(scores) / len(scores), 2)
    return average < 0.34, average
