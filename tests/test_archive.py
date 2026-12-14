import json

import pytest

from djlib import db
from djlib.archive import Move, apply_moves, plan_moves, undo_moves
from djlib.config import Rules


@pytest.fixture
def library(tmp_path, make_file, conn):
    lib = tmp_path / "lib"
    keep = make_file(lib, "A - Song.mp3", size=10)
    extra = make_file(lib, "dl/A - Song.mp3", size=10)
    db.set_meta(conn, {"library_root": str(lib.resolve())})
    for i, (path, decision) in enumerate([(keep, "keep"), (extra, "archive")], start=1):
        conn.execute(
            "INSERT INTO tracks (id, path, rel_path, filename, ext, size, kind, decision) "
            "VALUES (?, ?, ?, ?, '.mp3', 10, 'MAIN_SONG', ?)",
            (i, str(path.resolve()), str(path.relative_to(lib)), path.name, decision),
        )
    conn.commit()
    return lib


def test_plan_lists_only_archive_decisions_and_changes_nothing(tmp_path, library, conn):
    moves = plan_moves(conn, tmp_path / "archive", Rules())
    assert [m.dst.relative_to((tmp_path / "archive").resolve()).as_posix() for m in moves] == [
        "dl/A - Song.mp3"
    ]
    assert (library / "dl/A - Song.mp3").exists()


def test_apply_then_undo_round_trip(tmp_path, library, conn):
    log = tmp_path / "moves.jsonl"
    moves = plan_moves(conn, tmp_path / "archive", Rules())

    result = apply_moves(moves, log)
    assert result.moved == 1
    assert not (library / "dl/A - Song.mp3").exists()
    assert (tmp_path / "archive/dl/A - Song.mp3").read_bytes() == b"a" * 10
    entry = json.loads(log.read_text())
    assert entry["size"] == 10

    back = undo_moves(log)
    assert back.moved == 1
    assert (library / "dl/A - Song.mp3").read_bytes() == b"a" * 10
    assert not (tmp_path / "archive/dl/A - Song.mp3").exists()

    # A second undo finds nothing to move and says why.
    again = undo_moves(log)
    assert again.moved == 0
    assert again.skipped[0][1] == "not in the archive"


def test_apply_skips_changed_missing_and_existing(tmp_path, make_file):
    src = make_file(tmp_path, "src/a.mp3", size=10)
    changed = make_file(tmp_path, "src/b.mp3", size=12)
    taken = make_file(tmp_path, "src/c.mp3", size=10)
    make_file(tmp_path, "arc/c.mp3", size=10)
    moves = [
        Move(tmp_path / "src/gone.mp3", tmp_path / "arc/gone.mp3", 10),
        Move(changed, tmp_path / "arc/b.mp3", 10),
        Move(taken, tmp_path / "arc/c.mp3", 10),
        Move(src, tmp_path / "arc/a.mp3", 10),
    ]
    result = apply_moves(moves, tmp_path / "log.jsonl")
    assert result.moved == 1
    assert [reason for _, reason in result.skipped] == [
        "file is gone",
        "file changed since the scan",
        "a file already exists in the archive",
    ]
    assert changed.exists() and taken.exists()


def test_undo_does_not_overwrite_a_new_file(tmp_path, make_file):
    make_file(tmp_path, "arc/a.mp3")
    make_file(tmp_path, "src/a.mp3", fill=b"n")
    log = tmp_path / "log.jsonl"
    log.write_text(
        json.dumps({"src": str(tmp_path / "src/a.mp3"), "dst": str(tmp_path / "arc/a.mp3")}) + "\n\n"
    )
    result = undo_moves(log)
    assert result.moved == 0
    assert (tmp_path / "src/a.mp3").read_bytes().startswith(b"n")


def test_archive_inside_library_must_be_skipped_by_scan(library, conn):
    with pytest.raises(ValueError, match="not in skip_dirs"):
        plan_moves(conn, library / "Old", Rules())
    assert plan_moves(conn, library / "_ARCHIVE", Rules())


def test_plan_needs_a_scan(tmp_path, conn):
    with pytest.raises(ValueError, match="no scan"):
        plan_moves(conn, tmp_path / "archive", Rules())
