"""Move copies marked 'archive' into an archive folder, and put them back.

Files are moved, never deleted. Each move is written to a log as it happens,
so 'undo' can reverse the moves, newest first.
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from . import db
from .config import Rules


@dataclass(frozen=True)
class Move:
    src: Path
    dst: Path
    size: int


@dataclass
class MoveResult:
    moved: int = 0
    skipped: list[tuple[str, str]] = field(default_factory=list)


def plan_moves(conn: sqlite3.Connection, archive_root: str | Path, rules: Rules) -> list[Move]:
    """List the moves for every copy marked 'archive'. Changes nothing."""
    meta = db.get_meta(conn)
    if "library_root" not in meta:
        raise ValueError("The database has no scan. Run 'djlib scan' first.")
    library_root = Path(meta["library_root"])
    archive_root = Path(archive_root).resolve()
    if archive_root.is_relative_to(library_root) and archive_root.name not in rules.skip_dirs:
        raise ValueError(
            f"{archive_root} is inside the library but '{archive_root.name}' is not in skip_dirs, "
            "so the next scan would count archived copies again."
        )
    rows = conn.execute(
        "SELECT path, rel_path, size FROM tracks WHERE decision = 'archive' ORDER BY rel_path"
    ).fetchall()
    return [Move(Path(r["path"]), archive_root / r["rel_path"], r["size"]) for r in rows]


def apply_moves(moves: list[Move], log_path: str | Path) -> MoveResult:
    """Move each file unless it changed since the scan or the target already exists."""
    result = MoveResult()
    with open(log_path, "a", encoding="utf-8") as log:
        for move in moves:
            if not move.src.is_file():
                result.skipped.append((str(move.src), "file is gone"))
                continue
            if move.src.stat().st_size != move.size:
                result.skipped.append((str(move.src), "file changed since the scan"))
                continue
            if move.dst.exists():
                result.skipped.append((str(move.src), "a file already exists in the archive"))
                continue
            move.dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(move.src, move.dst)
            entry = {
                "src": str(move.src),
                "dst": str(move.dst),
                "size": move.size,
                "moved_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            }
            log.write(json.dumps(entry) + "\n")
            log.flush()
            result.moved += 1
    return result


def undo_moves(log_path: str | Path) -> MoveResult:
    """Move files back to where they were, newest move first."""
    result = MoveResult()
    with open(log_path, encoding="utf-8") as log:
        entries = [json.loads(line) for line in log if line.strip()]
    for entry in reversed(entries):
        src, dst = Path(entry["src"]), Path(entry["dst"])
        if not dst.is_file():
            result.skipped.append((str(src), "not in the archive"))
            continue
        if src.exists():
            result.skipped.append((str(src), "a file is already at the original place"))
            continue
        src.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(dst, src)
        result.moved += 1
    return result
