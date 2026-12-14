import csv

from djlib import db
from djlib.cli import main
from djlib.report import build_report, human_size
from djlib.tags import read_tags


def test_demo_runs_every_rule(tmp_path, capsys):
    assert main(["demo", str(tmp_path / "demo")]) == 0
    out = capsys.readouterr().out
    assert "21 audio files" in out
    assert "6 duplicate groups, 5 copies marked to archive" in out
    report = (tmp_path / "demo/report.md").read_text()
    for rule in ("clean-explicit", "own-edit", "played", "keep-folder", "best-copy", "identical"):
        assert f"| {rule} | 1 |" in report
    assert "| Matched to Rekordbox | 3 |" in report


def test_demo_refuses_a_folder_with_files(tmp_path, capsys):
    (tmp_path / "library").mkdir()
    (tmp_path / "library/x").write_text("x")
    assert main(["demo", str(tmp_path)]) == 2
    assert "already has files" in capsys.readouterr().err


def test_full_cli_flow(tmp_path, capsys):
    main(["demo", str(tmp_path / "demo")])
    lib, dbp = tmp_path / "demo/library", tmp_path / "demo2.db"
    rules = str(tmp_path / "demo/rules.toml")

    assert (
        main(
            [
                "scan",
                str(lib),
                "--db",
                str(dbp),
                "--rules",
                rules,
                "--rekordbox",
                str(tmp_path / "demo/rekordbox.xml"),
            ]
        )
        == 0
    )
    assert "Rekordbox: 3 tracks in the export, 3 matched." in capsys.readouterr().out

    assert main(["dupes", "--db", str(dbp), "--rules", rules, "--csv", str(tmp_path / "d.csv")]) == 0
    with open(tmp_path / "d.csv", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 12
    assert {r["decision"] for r in rows} == {"keep", "keep-both", "archive"}

    assert main(["report", "--db", str(dbp)]) == 0
    assert "# Library report" in capsys.readouterr().out
    assert main(["report", "--db", str(dbp), "--out", str(tmp_path / "r.md")]) == 0
    assert (tmp_path / "r.md").exists()

    archive_dir, log = tmp_path / "arc", tmp_path / "moves.jsonl"
    assert main(["archive", "--db", str(dbp), "--to", str(archive_dir), "--rules", rules]) == 0
    assert "5 files would move. Nothing was changed." in capsys.readouterr().out
    assert not archive_dir.exists()

    assert (
        main(
            [
                "archive",
                "--db",
                str(dbp),
                "--to",
                str(archive_dir),
                "--rules",
                rules,
                "--apply",
                "--log",
                str(log),
            ]
        )
        == 0
    )
    assert "Moved 5 files" in capsys.readouterr().out
    assert len(list(archive_dir.rglob("*.wav"))) == 5

    assert main(["archive", "--db", str(dbp), "--to", str(archive_dir), "--apply", "--log", str(log)]) == 0
    assert "skipped" in capsys.readouterr().out

    assert main(["undo", "--log", str(log)]) == 0
    assert "Moved 5 files back." in capsys.readouterr().out
    assert main(["undo", "--log", str(log)]) == 0
    assert "skipped" in capsys.readouterr().out
    assert not list(archive_dir.rglob("*.wav"))


def test_scan_without_rekordbox_and_errors(tmp_path, capsys):
    lib = tmp_path / "lib"
    lib.mkdir()
    assert main(["scan", str(lib), "--db", str(tmp_path / "x.db"), "--no-tags", "--no-hash"]) == 0
    assert "Rekordbox" not in capsys.readouterr().out
    assert main(["scan", str(lib), "--db", str(lib / "x.db")]) == 2
    assert main(["undo", "--log", str(tmp_path / "missing.jsonl")]) == 2


def test_report_on_an_empty_database(tmp_path):
    conn = db.connect(tmp_path / "e.db")
    assert "No scan" in build_report(conn)
    db.set_meta(conn, {"scanned_at": "now"})
    text = build_report(conn)
    assert "| Audio files | 0 (0 B) |" in text
    assert "## Duplicates" not in text
    conn.close()


def test_human_size():
    assert human_size(512) == "512 B"
    assert human_size(2048) == "2.0 KB"
    assert human_size(5 * 1024**4) == "5.0 TB"


def test_read_tags_handles_bad_and_unknown_files(tmp_path):
    bad = tmp_path / "bad.mp3"
    bad.write_bytes(b"\xff\xfb" + b"\x00" * 10)
    assert read_tags(bad).get("artist") is None
    txt = tmp_path / "notes.wav"
    txt.write_text("not audio")
    assert read_tags(txt) == {}
    assert read_tags(tmp_path / "missing.mp3") == {}


def test_read_tags_from_demo_file(tmp_path):
    main(["demo", str(tmp_path / "d")])
    tags = read_tags(tmp_path / "d/library/Sample Singer - Sunrise.wav")
    assert (tags["artist"], tags["title"], tags["advisory"]) == ("Sample Singer", "Sunrise", "1")
    assert round(tags["duration"]) == 3
    untagged = read_tags(tmp_path / "d/library/Sounds/Air Horn SFX.wav")
    assert untagged["artist"] is None


def test_module_entry_point(tmp_path):
    import subprocess
    import sys

    result = subprocess.run(  # noqa: S603 - fixed arguments
        [sys.executable, "-m", "djlib", "--version"], capture_output=True, text=True, check=True
    )
    assert result.stdout.startswith("djlib ")
