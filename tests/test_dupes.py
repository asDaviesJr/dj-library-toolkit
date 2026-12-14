from djlib import dupes
from djlib.config import Rules
from djlib.dupes import ARCHIVE, KEEP, KEEP_BOTH, REVIEW, Member, group_key, resolve_group


def m(
    id,
    filename="A - Song.mp3",
    *,
    rel=None,
    ext=".mp3",
    size=1000,
    quality="Excellent",
    bitrate=320_000,
    plays=0,
    artist="A",
    title="Song",
    explicit="Unknown",
    hits="",
):
    return Member(
        id, rel or filename, filename, ext, size, quality, bitrate, plays, artist, title, explicit, hits
    )


def decide(members, rules=None):
    return {d.member_id: (d.decision, d.rule) for d in resolve_group(members, rules or Rules())}


def test_group_key_merges_credit_and_version_variants():
    assert group_key("Main, Guest", "Song (feat. Guest)", "x.mp3") == group_key("Main", "Song", "y.mp3")
    assert group_key("Main", "Song (Clean)", "x.mp3") == group_key("Main", "Song", "y.mp3")
    assert group_key(None, None, "01 Main - Song.mp3") == group_key("Main", "Song", "z.mp3")
    assert group_key("Main", "Song (Remix)", "x.mp3") != group_key("Main", "Song", "y.mp3")
    assert group_key(None, None, "---.mp3") == "|"


def test_clean_and_explicit_versions_are_both_kept():
    result = decide([m(1, explicit="Clean"), m(2, explicit="Explicit"), m(3)])
    assert set(result.values()) == {(KEEP_BOTH, "clean-explicit")}


def test_own_edits_keep_every_copy_and_played_originals():
    rules = Rules(own_edit_terms=("dj example",))
    result = decide(
        [
            m(1, "A - Song (DJ Example Edit).mp3"),
            m(2, "A - Song (DJ Example Edit).wav", ext=".wav"),
            m(3, plays=2),
            m(4),
        ],
        rules,
    )
    assert result == {
        1: (KEEP_BOTH, "own-edit"),
        2: (KEEP_BOTH, "own-edit"),
        3: (KEEP, "own-edit"),
        4: (ARCHIVE, "own-edit"),
    }


def test_own_edit_rule_is_off_without_terms():
    result = decide([m(1, "A - Song (DJ Example Edit).mp3", bitrate=128_000, quality="Fair"), m(2)])
    assert result[2] == (KEEP, "best-copy")


def test_played_copies_win_over_quality():
    result = decide([m(1, quality="Fair", bitrate=128_000, plays=4), m(2)])
    assert result == {1: (KEEP, "played"), 2: (ARCHIVE, "played")}


def test_protected_folder_copy_is_kept():
    rules = Rules(keep_folders=("kids party",))
    result = decide([m(1, rel="Kids Party/A - Song.mp3", quality="Fair"), m(2, rel="A - Song.mp3")], rules)
    assert result == {1: (KEEP, "keep-folder"), 2: (ARCHIVE, "keep-folder")}


def test_played_and_protected_are_both_kept():
    rules = Rules(keep_folders=("kids party",))
    result = decide([m(1, rel="Kids Party/A - Song.mp3"), m(2, plays=1), m(3)], rules)
    assert result == {1: (KEEP, "played"), 2: (KEEP, "played"), 3: (ARCHIVE, "played")}


def test_best_copy_by_quality_then_bitrate_then_format():
    assert decide([m(1, quality="Good"), m(2)])[2] == (KEEP, "best-copy")
    assert decide([m(1, bitrate=256_000), m(2)])[2] == (KEEP, "best-copy")
    # Same quality and bitrate: MP3 is preferred over M4A.
    assert decide([m(1, ext=".m4a"), m(2, ext=".mp3")])[2] == (KEEP, "best-copy")


def test_identical_encodes_keep_largest_then_shortest_name():
    result = decide([m(1, "A - Song copy.mp3"), m(2, "A - Song.mp3"), m(3, "A - Song (2).mp3", size=999)])
    assert result == {1: (ARCHIVE, "identical"), 2: (KEEP, "identical"), 3: (ARCHIVE, "identical")}


def test_tie_at_the_top_with_a_lower_copy_needs_review():
    result = decide([m(1), m(2), m(3, quality="Poor", bitrate=96_000)])
    assert set(result.values()) == {(REVIEW, "manual")}


def test_run_dupes_writes_decisions_and_flags(conn, rules):
    rows = [
        ("A - Song.mp3", "MAIN_SONG", 2, "", "Excellent"),
        ("dl/A - Song.mp3", "MAIN_SONG", 0, "", "Excellent"),
        ("y2mate.com - B - Tune.mp3", "MAIN_SONG", 0, "y2mate", "Excellent"),
        ("B - Tune.mp3", "MAIN_SONG", 0, "", "Good"),
        ("C - Alone.mp3", "MAIN_SONG", 0, "", "Excellent"),
        ("Sets/A - Song.mp3", "SELF_MADE", 0, "", "Excellent"),
    ]
    for i, (rel, kind, plays, hits, quality) in enumerate(rows, start=1):
        conn.execute(
            "INSERT INTO tracks (id, path, rel_path, filename, ext, size, kind, quality, bitrate, "
            "play_count, download_hits, explicit) "
            "VALUES (?, ?, ?, ?, '.mp3', 100, ?, ?, 320000, ?, ?, 'Unknown')",
            (i, "/lib/" + rel, rel, rel.split("/")[-1], kind, quality, plays, hits),
        )
    summary = dupes.run_dupes(conn, rules)
    assert (summary.groups, summary.copies, summary.to_archive, summary.needs_review) == (2, 4, 2, 0)
    assert summary.flagged == 1
    assert dict(summary.by_rule) == {"played": 1, "best-copy": 1}
    got = {r["rel_path"]: (r["decision"], r["decision_flags"]) for r in conn.execute("SELECT * FROM tracks")}
    assert got["y2mate.com - B - Tune.mp3"] == (KEEP, "check-ending")
    assert got["C - Alone.mp3"] == (None, None)
    assert got["Sets/A - Song.mp3"] == (None, None)

    # Running again replaces the earlier decisions instead of adding to them.
    again = dupes.run_dupes(conn, rules)
    assert again.groups == 2
