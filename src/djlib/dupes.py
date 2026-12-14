"""Group copies of the same song and decide which copy to keep.

Each group goes through an ordered list of rules. The first rule that applies
decides the whole group. Nothing is moved or deleted here: decisions are only
written to the database.
"""

from __future__ import annotations

import os
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .config import Rules
from .textnorm import core_title, parse_artist_title, primary_artist, simple_norm

KEEP, KEEP_BOTH, ARCHIVE, REVIEW = "keep", "keep-both", "archive", "review"

QUALITY_RANK = {"Excellent": 5, "Very Good": 4, "Good": 3, "Fair": 2, "Poor": 1}
# Tie-break when quality and bitrate are equal: MP3 plays on every DJ player.
FORMAT_RANK = {".mp3": 3, ".flac": 2, ".wav": 2, ".aiff": 2, ".aif": 2, ".m4a": 1, ".aac": 1}


@dataclass(frozen=True)
class Member:
    id: int
    rel_path: str
    filename: str
    ext: str
    size: int
    quality: str
    bitrate: int | None
    play_count: int
    artist: str | None
    title: str | None
    explicit: str
    download_hits: str


@dataclass(frozen=True)
class Decision:
    member_id: int
    decision: str
    rule: str
    reason: str
    flags: tuple[str, ...] = ()


@dataclass
class DupeSummary:
    groups: int = 0
    copies: int = 0
    to_archive: int = 0
    needs_review: int = 0
    flagged: int = 0
    by_rule: Counter = field(default_factory=Counter)


def group_key(artist: str | None, title: str | None, filename: str) -> str:
    file_artist, file_title = parse_artist_title(filename)
    a = primary_artist(artist or file_artist)
    t = core_title(title or file_title) or simple_norm(os.path.splitext(filename)[0])
    return f"{a}|{t}"


def _best_key(m: Member) -> tuple[int, int, int]:
    return (QUALITY_RANK.get(m.quality, 0), m.bitrate or 0, FORMAT_RANK.get(m.ext, 0))


def _contains_any(terms: tuple[str, ...], text: str) -> bool:
    text = text.lower()
    return any(term in text for term in terms)


def resolve_group(members: list[Member], rules: Rules) -> list[Decision]:
    """Apply the rules in order and return one decision per member."""

    def all_as(decision: str, rule: str, reason: str) -> list[Decision]:
        return [Decision(m.id, decision, rule, reason) for m in members]

    # 1. A clean and an explicit version are different songs for a DJ. Keep both.
    labels = {m.explicit for m in members}
    if {"Clean", "Explicit"} <= labels:
        return all_as(KEEP_BOTH, "clean-explicit", "clean and explicit versions")

    # 2. Your own edits: keep every copy and format, plus any played copy of the original.
    own = [m for m in members if _contains_any(rules.own_edit_terms, f"{m.artist or ''} {m.filename}")]
    if rules.own_edit_terms and own:
        own_ids = {m.id for m in own}
        out = []
        for m in members:
            if m.id in own_ids:
                out.append(Decision(m.id, KEEP_BOTH, "own-edit", "your edit; every copy kept"))
            elif m.play_count > 0:
                out.append(Decision(m.id, KEEP, "own-edit", f"played {m.play_count} times"))
            else:
                out.append(Decision(m.id, ARCHIVE, "own-edit", "copy of a song you have your own edit of"))
        return out

    # 3 and 4. Copies you have played, or that sit in a folder you protect, stay.
    played = {m.id: f"played {m.play_count} times" for m in members if m.play_count > 0}
    folder = {
        m.id: "in a protected folder"
        for m in members
        if rules.keep_folders and _contains_any(rules.keep_folders, os.path.dirname(m.rel_path))
    }
    if played or folder:
        rule = "played" if played else "keep-folder"
        return [
            Decision(m.id, KEEP, rule, played.get(m.id) or folder[m.id])
            if m.id in played or m.id in folder
            else Decision(m.id, ARCHIVE, rule, "another copy was played or is protected")
            for m in members
        ]

    # 5. One copy is clearly better: quality, then bitrate, then format.
    ranked = sorted(members, key=lambda m: (*_best_key(m), m.size), reverse=True)
    top, second = ranked[0], ranked[1]
    if _best_key(top) != _best_key(second):
        out = [
            Decision(
                top.id,
                KEEP,
                "best-copy",
                f"best copy ({top.quality}, {(top.bitrate or 0) // 1000} kbps, {top.ext})",
            )
        ]
        out += [
            Decision(m.id, ARCHIVE, "best-copy", f"lower copy ({m.quality}, {m.ext})") for m in ranked[1:]
        ]
        return out

    # 6. Every copy is the same encode: keep the largest file with the shortest name.
    if all(_best_key(m) == _best_key(top) for m in members):
        keeper = max(members, key=lambda m: (m.size, -len(m.filename)))
        return [
            Decision(m.id, KEEP, "identical", "identical encode; kept one")
            if m.id == keeper.id
            else Decision(m.id, ARCHIVE, "identical", "identical encode")
            for m in members
        ]

    # 7. Anything else needs a person.
    return all_as(REVIEW, "manual", "no rule decided this group")


def _flags(m: Member, decision: str) -> tuple[str, ...]:
    # Converter downloads sometimes have dead air or noise at the end.
    if decision in (KEEP, KEEP_BOTH) and m.download_hits:
        return ("check-ending",)
    return ()


def run_dupes(conn: sqlite3.Connection, rules: Rules) -> DupeSummary:
    """Group songs, decide each group, and store the decisions. Replaces earlier decisions."""
    rows = conn.execute(
        "SELECT id, rel_path, filename, ext, size, quality, bitrate, play_count, artist, title, "
        "explicit, download_hits FROM tracks WHERE kind IN ('MAIN_SONG', 'POSSIBLE_MIX') ORDER BY rel_path"
    ).fetchall()
    groups: dict[str, list[Member]] = defaultdict(list)
    for row in rows:
        m = Member(**{k: row[k] for k in row.keys()})  # noqa: SIM118 - sqlite3.Row
        groups[group_key(m.artist, m.title, m.filename)].append(m)

    summary = DupeSummary()
    with conn:
        conn.execute(
            "UPDATE tracks SET dup_group = NULL, decision = NULL, decision_rule = NULL, "
            "decision_reason = NULL, decision_flags = NULL"
        )
        for key, members in sorted(groups.items()):
            if len(members) < 2:
                continue
            summary.groups += 1
            summary.copies += len(members)
            by_id = {m.id: m for m in members}
            decisions = resolve_group(members, rules)
            summary.by_rule[decisions[0].rule] += 1
            for d in decisions:
                flags = _flags(by_id[d.member_id], d.decision)
                summary.to_archive += d.decision == ARCHIVE
                summary.needs_review += d.decision == REVIEW
                summary.flagged += bool(flags)
                conn.execute(
                    "UPDATE tracks SET dup_group = ?, decision = ?, decision_rule = ?, "
                    "decision_reason = ?, decision_flags = ? WHERE id = ?",
                    (key, d.decision, d.rule, d.reason, ",".join(flags), d.member_id),
                )
    return summary
