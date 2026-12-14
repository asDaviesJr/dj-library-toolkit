"""Command line entry point: djlib scan | dupes | report | archive | undo | demo."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from . import __version__, archive, db, demo, dupes, report, scan
from .config import load_rules
from .report import human_size


def _cmd_scan(args: argparse.Namespace) -> int:
    rules = load_rules(args.rules)
    s = scan.scan_library(
        args.library,
        args.db,
        rules,
        rekordbox_xml=args.rekordbox,
        read_audio_tags=not args.no_tags,
        hash_files=not args.no_hash,
    )
    print(
        f"Scanned {s.entries} entries: {s.audio} audio files ({human_size(s.audio_bytes)}), "
        f"{s.shadow} system files, {s.other} other files."
    )
    if args.rekordbox:
        print(f"Rekordbox: {s.rekordbox_tracks} tracks in the export, {s.rekordbox_matched} matched.")
    print(f"Results saved to {args.db}. Nothing in {args.library} was changed.")
    return 0


def _cmd_dupes(args: argparse.Namespace) -> int:
    rules = load_rules(args.rules)
    conn = db.connect(args.db)
    s = dupes.run_dupes(conn, rules)
    print(f"{s.groups} duplicate groups ({s.copies} copies).")
    for rule, n in s.by_rule.most_common():
        print(f"  {rule}: {n} groups")
    print(
        f"{s.to_archive} copies marked to archive, {s.needs_review} need review, "
        f"{s.flagged} kept copies flagged to check."
    )
    if args.csv:
        rows = conn.execute(
            "SELECT dup_group, decision, decision_rule, decision_reason, decision_flags, quality, "
            "bitrate, ext, play_count, rel_path FROM tracks WHERE dup_group IS NOT NULL "
            "ORDER BY dup_group, decision, rel_path"
        ).fetchall()
        with open(args.csv, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(rows[0].keys() if rows else [])
            writer.writerows(tuple(r) for r in rows)
        print(f"Decisions written to {args.csv}.")
    conn.close()
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    conn = db.connect(args.db)
    text = report.build_report(conn)
    conn.close()
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Report written to {args.out}.")
    else:
        print(text)
    return 0


def _cmd_archive(args: argparse.Namespace) -> int:
    rules = load_rules(args.rules)
    conn = db.connect(args.db)
    moves = archive.plan_moves(conn, args.to, rules)
    conn.close()
    for m in moves:
        print(f"  {m.src}\n    -> {m.dst}")
    if not args.apply:
        print(f"{len(moves)} files would move. Nothing was changed. Add --apply to move them.")
        return 0
    result = archive.apply_moves(moves, args.log)
    print(f"Moved {result.moved} files. Undo log: {args.log}")
    for path, reason in result.skipped:
        print(f"  skipped {path}: {reason}")
    return 0


def _cmd_undo(args: argparse.Namespace) -> int:
    result = archive.undo_moves(args.log)
    print(f"Moved {result.moved} files back.")
    for path, reason in result.skipped:
        print(f"  skipped {path}: {reason}")
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    out = Path(args.out)
    paths = demo.build_demo(out)
    rules = load_rules(paths["rules"])
    db_path = out / "library.db"
    s = scan.scan_library(paths["library"], db_path, rules, rekordbox_xml=paths["rekordbox"])
    conn = db.connect(db_path)
    d = dupes.run_dupes(conn, rules)
    (out / "report.md").write_text(report.build_report(conn), encoding="utf-8")
    conn.close()
    print(f"Demo library: {paths['library']} ({s.audio} audio files).")
    print(f"{d.groups} duplicate groups, {d.to_archive} copies marked to archive.")
    print(f"Report: {out / 'report.md'}")
    print(f"Try: djlib archive --db {db_path} --to {out / 'archive'}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="djlib", description="Audit and tidy a DJ music library.")
    parser.add_argument("--version", action="version", version=f"djlib {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("scan", help="read a library folder into a database (read only)")
    p.add_argument("library", help="music folder or drive to scan")
    p.add_argument("--db", required=True, help="SQLite file to write (outside the library)")
    p.add_argument("--rekordbox", help="Rekordbox collection XML export")
    p.add_argument("--rules", help="TOML file with your rules")
    p.add_argument("--no-tags", action="store_true", help="skip reading tags (faster)")
    p.add_argument("--no-hash", action="store_true", help="skip byte-identical check (faster)")
    p.set_defaults(func=_cmd_scan)

    p = sub.add_parser("dupes", help="group copies and decide which to keep")
    p.add_argument("--db", required=True)
    p.add_argument("--rules", help="TOML file with your rules")
    p.add_argument("--csv", help="also write every decision to this CSV file")
    p.set_defaults(func=_cmd_dupes)

    p = sub.add_parser("report", help="write a Markdown report")
    p.add_argument("--db", required=True)
    p.add_argument("--out", help="file to write; prints to the screen if left out")
    p.set_defaults(func=_cmd_report)

    p = sub.add_parser("archive", help="move copies marked 'archive' (preview unless --apply)")
    p.add_argument("--db", required=True)
    p.add_argument("--to", required=True, help="archive folder")
    p.add_argument("--rules", help="TOML file with your rules")
    p.add_argument("--apply", action="store_true", help="really move the files")
    p.add_argument("--log", default="djlib-moves.jsonl", help="undo log (default: djlib-moves.jsonl)")
    p.set_defaults(func=_cmd_archive)

    p = sub.add_parser("undo", help="move archived files back using the undo log")
    p.add_argument("--log", required=True)
    p.set_defaults(func=_cmd_undo)

    p = sub.add_parser("demo", help="build a made-up library and run every step on it")
    p.add_argument("out", help="empty folder for the demo")
    p.set_defaults(func=_cmd_demo)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
