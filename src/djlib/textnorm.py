"""Text helpers for comparing artist and title strings."""

from __future__ import annotations

import os
import re

_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_BRACKETS = re.compile(r"\[[^\]]*\]|\([^)]*\)")
_NOISE = re.compile(r"\b(official|audio|video|lyrics?|hd|hq|4k)\b")
_ARTIST_SPLIT = re.compile(r",|&|/|\s+x\s+|\b(?:featuring|feat|ft)\b\.?", re.IGNORECASE)
_FEAT = re.compile(r"[(\[]\s*(?:featuring|feat|ft)\b[^)\]]*[)\]]", re.IGNORECASE)
_VERSION_MARK = re.compile(r"[(\[]\s*(?:clean|explicit|dirty)(?:\s+version)?\s*[)\]]", re.IGNORECASE)
_SITE_PREFIX = re.compile(r"^\s*\[?[A-Za-z0-9.\-]+\.(?:com|net|org)\]?\s*-\s*", re.IGNORECASE)
_TAG_PREFIX = re.compile(r"^\s*\[[^\]]+\]\s*")
_TRACK_NO = re.compile(r"^\s*\d{1,3}[.\-\s]+")


def simple_norm(text: str | None) -> str:
    """Lower case, letters and digits only, single spaces."""
    if not text:
        return ""
    return _NON_ALNUM.sub(" ", text.lower()).strip()


def loose_norm(text: str | None) -> str:
    """Like simple_norm, but also drops bracketed text and words such as 'official'."""
    if not text:
        return ""
    text = _BRACKETS.sub(" ", text.lower())
    text = _NOISE.sub(" ", text)
    return simple_norm(text)


def token_overlap(a: str | None, b: str | None) -> float:
    """Share of words two strings have in common, from 0 to 1."""
    ta, tb = set(loose_norm(a).split()), set(loose_norm(b).split())
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def primary_artist(artist: str | None) -> str:
    """First credited artist: 'A, B', 'A feat. B', 'A & B' and 'A x B' all give 'a'."""
    if not artist:
        return ""
    return simple_norm(_ARTIST_SPLIT.split(artist)[0])


def core_title(title: str | None) -> str:
    """Title without featured artists or clean/explicit markers."""
    if not title:
        return ""
    title = _FEAT.sub(" ", title)
    title = _VERSION_MARK.sub(" ", title)
    return simple_norm(title)


def parse_artist_title(filename: str) -> tuple[str, str]:
    """Best guess at (artist, title) from a file name like '01 Artist - Title.mp3'."""
    name = os.path.splitext(filename)[0]
    name = _SITE_PREFIX.sub("", name)
    name = _TAG_PREFIX.sub("", name)
    name = _TRACK_NO.sub("", name)
    if " - " in name:
        artist, title = name.split(" - ", 1)
        return artist.strip(), title.strip()
    return "", name.strip()
