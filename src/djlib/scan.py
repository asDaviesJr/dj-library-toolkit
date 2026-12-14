"""Walk a music folder and record what is there. Never writes to the folder."""

from __future__ import annotations

import datetime as dt
import hashlib
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import classify, db
from .config import Rules
from .rekordbox import RekordboxIndex
from .tags import read_tags

SHADOW_NAMES = frozenset({".DS_Store", "Thumbs.db", "desktop.ini"})

TagReader = Callable[[Path], dict[str, Any]]


@dataclass
class ScanSummary:
    entries: int = 0
    shadow: int = 0
    other: int = 0
    audio: int = 0
    audio_bytes: int = 0
    unreadable_tags: int = 0
    rekordbox_tracks: int = 0
    rekordbox_matched: int = 0


def is_shadow(name: str) -> bool:
    """macOS '._' copies and system files that are not music."""
    return name.startswith("._") or name in SHADOW_NAMES


def content_hash(path: Path, size: int, sample_bytes: int) -> str:
    """SHA-256 of the first and last sample_bytes plus the size.

    Reading two ends instead of the whole file keeps a large library fast, and is
    enough to find byte-identical copies.
    """
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        digest.update(fh.read(sample_bytes))
        if size > 2 * sample_bytes:
            fh.seek(-sample_bytes, os.SEEK_END)
            digest.update(fh.read(sample_bytes))
    digest.update(str(size).encode())
    return digest.hexdigest()


def _check_output_outside(root: Path, db_path: Path) -> None:
    if db_path.resolve().is_relative_to(root.resolve()):
        raise ValueError(
            f"The database {db_path} is inside the folder being scanned. "
            "Put it somewhere else so the scan never writes to the library."
        )


def scan_library(
    root: str | Path,
    db_path: str | Path,
    rules: Rules,
    rekordbox_xml: str | Path | None = None,
    read_audio_tags: bool = True,
    hash_files: bool = True,
    tag_reader: TagReader = read_tags,
) -> ScanSummary:
    """Scan root and replace the contents of the database at db_path."""
    root, db_path = Path(root), Path(db_path)
    if not root.is_dir():
        raise ValueError(f"{root} is not a folder")
    _check_output_outside(root, db_path)

    rb = RekordboxIndex.load(rekordbox_xml) if rekordbox_xml else None
    summary = ScanSummary(rekordbox_tracks=rb.count if rb else 0)
    sample = int(rules.hash_sample_mb * 1024 * 1024)
    rows: list[dict[str, Any]] = []

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in rules.skip_dirs)
        for name in sorted(filenames):
            summary.entries += 1
            path = Path(dirpath) / name
            if is_shadow(name):
                summary.shadow += 1
                continue
            ext = path.suffix.lower()
            if ext not in classify.AUDIO_EXTS or path.is_symlink():
                summary.other += 1
                continue
            rows.append(
                _describe(
                    path, root, ext, rules, rb, read_audio_tags, hash_files, sample, tag_reader, summary
                )
            )

    conn = db.connect(db_path)
    with conn:
        conn.execute("DELETE FROM tracks")
        conn.execute("DELETE FROM meta")
        if rows:
            columns = list(rows[0])
            conn.executemany(
                f"INSERT INTO tracks ({', '.join(columns)}) "  # noqa: S608 - fixed column names
                f"VALUES ({', '.join('?' for _ in columns)})",
                [tuple(r[c] for c in columns) for r in rows],
            )
        db.set_meta(
            conn,
            {
                "library_root": str(root.resolve()),
                "scanned_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                "rekordbox_xml": str(rekordbox_xml or ""),
                **{f"scan_{k}": v for k, v in vars(summary).items()},
            },
        )
    conn.close()
    return summary


def _describe(
    path: Path,
    root: Path,
    ext: str,
    rules: Rules,
    rb: RekordboxIndex | None,
    read_audio_tags: bool,
    hash_files: bool,
    sample: int,
    tag_reader: TagReader,
    summary: ScanSummary,
) -> dict[str, Any]:
    size = path.stat().st_size
    tags = tag_reader(path) if read_audio_tags else {}
    if read_audio_tags and not tags:
        summary.unreadable_tags += 1
    summary.audio += 1
    summary.audio_bytes += size

    artist, title = tags.get("artist"), tags.get("title")
    duration = tags.get("duration")
    kind = classify.classify_kind(path.name, duration, size, rules)
    quality = classify.score_quality(ext, tags.get("bitrate"), tags.get("sample_rate"), size, duration)
    explicit = classify.classify_explicit(path.name, title, tags.get("advisory"))
    # Only songs are checked: your own sets and sound effects are named freely.
    mismatch, mismatch_score = (False, None)
    if kind.value in (classify.MAIN_SONG, classify.POSSIBLE_MIX):
        mismatch, mismatch_score = classify.metadata_mismatch(path.name, artist, title)
    hits = classify.download_hits(rules, path.name, artist, title, tags.get("album"))

    record, matched_by = (None, "")
    if rb is not None:
        record, matched_by = rb.match(path.name, artist, title)
        if record:
            summary.rekordbox_matched += 1

    return {
        "path": str(path.resolve()),
        "rel_path": str(path.relative_to(root)),
        "filename": path.name,
        "ext": ext,
        "size": size,
        "content_hash": content_hash(path, size, sample) if hash_files else None,
        "artist": artist,
        "title": title,
        "album": tags.get("album"),
        "genre": tags.get("genre"),
        "duration": duration,
        "bitrate": tags.get("bitrate"),
        "sample_rate": tags.get("sample_rate"),
        "advisory": tags.get("advisory"),
        "kind": kind.value,
        "kind_reason": kind.reason,
        "quality": quality.value,
        "quality_reason": quality.reason,
        "explicit": explicit.value,
        "explicit_confidence": explicit.confidence,
        "explicit_evidence": explicit.evidence,
        "download_hits": ",".join(hits),
        "mismatch": int(mismatch),
        "mismatch_score": mismatch_score,
        "rb_match": matched_by,
        "play_count": record.play_count if record else 0,
        "rating": record.rating if record else 0,
        "bpm": record.bpm if record else None,
        "musical_key": record.key if record else None,
    }
