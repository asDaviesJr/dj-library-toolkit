"""Markdown report built from the database."""

from __future__ import annotations

import sqlite3

from . import db
from .classify import QUALITY_ORDER


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def _table(headers: tuple[str, ...], rows: list[tuple]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return lines + [""]


def _counts(conn: sqlite3.Connection, column: str) -> list[tuple[str, int]]:
    rows = conn.execute(
        f"SELECT COALESCE({column}, '') AS v, COUNT(*) AS n FROM tracks "  # noqa: S608 - fixed names
        "GROUP BY v ORDER BY n DESC, v"
    ).fetchall()
    return [(r["v"] or "(none)", r["n"]) for r in rows]


def build_report(conn: sqlite3.Connection) -> str:
    meta = db.get_meta(conn)
    total = conn.execute("SELECT COUNT(*) FROM tracks").fetchone()[0]
    if not meta:
        return "# Library report\n\nNo scan in this database yet.\n"

    def pct(n: int) -> str:
        return f"{100 * n / total:.1f}%" if total else "0%"

    out = [
        "# Library report",
        "",
        f"Scanned {meta.get('scanned_at', '?')}. The scan only reads files.",
        "",
        "## Summary",
        "",
    ]
    played = conn.execute("SELECT COUNT(*) FROM tracks WHERE play_count > 0").fetchone()[0]
    out += _table(
        ("Item", "Count"),
        [
            ("Entries walked", meta.get("scan_entries", 0)),
            ("System files skipped (._ and .DS_Store)", meta.get("scan_shadow", 0)),
            ("Other files (not audio)", meta.get("scan_other", 0)),
            ("Audio files", f"{total} ({human_size(int(meta.get('scan_audio_bytes', 0)))})"),
            ("Files with unreadable tags", meta.get("scan_unreadable_tags", 0)),
            ("Matched to Rekordbox", meta.get("scan_rekordbox_matched", 0)),
            ("Played at least once", played),
        ],
    )

    out += ["## What each file is", ""]
    out += _table(("Kind", "Count", "Share"), [(k, n, pct(n)) for k, n in _counts(conn, "kind")])

    quality = dict(_counts(conn, "quality"))
    out += ["## Audio quality", ""]
    out += _table(
        ("Grade", "Count", "Share"),
        [(g, quality[g], pct(quality[g])) for g in QUALITY_ORDER if g in quality],
    )

    out += ["## Formats", ""]
    out += _table(("Format", "Count"), _counts(conn, "ext"))

    out += ["## Clean or explicit", ""]
    out += _table(("Label", "Count", "Share"), [(k, n, pct(n)) for k, n in _counts(conn, "explicit")])

    missing = [
        (field.title(), n, pct(n))
        for field in ("artist", "title", "album", "genre")
        for n in [
            conn.execute(
                f"SELECT COUNT(*) FROM tracks WHERE COALESCE({field}, '') = ''"  # noqa: S608 - fixed names
            ).fetchone()[0]
        ]
    ]
    out += ["## Missing tags", ""]
    out += _table(("Tag", "Missing", "Share"), missing)

    downloads = conn.execute("SELECT COUNT(*) FROM tracks WHERE download_hits != ''").fetchone()[0]
    mismatches = conn.execute("SELECT COUNT(*) FROM tracks WHERE mismatch = 1").fetchone()[0]
    exact = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(n - 1), 0) FROM (SELECT COUNT(*) AS n FROM tracks "
        "WHERE content_hash IS NOT NULL GROUP BY content_hash HAVING n > 1)"
    ).fetchone()
    out += ["## Things to check", ""]
    out += _table(
        ("Check", "Count"),
        [
            ("Files from converter or download sites", downloads),
            ("Tags that disagree with the file name", mismatches),
            ("Byte-identical groups (extra copies)", f"{exact[0]} ({exact[1]})"),
        ],
    )

    groups = conn.execute(
        "SELECT COUNT(DISTINCT dup_group) FROM tracks WHERE dup_group IS NOT NULL"
    ).fetchone()[0]
    if groups:
        out += ["## Duplicates", ""]
        rule_rows = conn.execute(
            "SELECT decision_rule AS rule, COUNT(DISTINCT dup_group) AS n FROM tracks "
            "WHERE dup_group IS NOT NULL GROUP BY rule ORDER BY n DESC, rule"
        ).fetchall()
        out += _table(("Rule that decided the group", "Groups"), [(r["rule"], r["n"]) for r in rule_rows])
        out += _table(("Decision", "Copies"), _counts_where(conn))
    return "\n".join(out).rstrip() + "\n"


def _counts_where(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    rows = conn.execute(
        "SELECT decision, COUNT(*) AS n FROM tracks WHERE decision IS NOT NULL "
        "GROUP BY decision ORDER BY n DESC, decision"
    ).fetchall()
    return [(r["decision"], r["n"]) for r in rows]
