# DJ Library Toolkit

A Python command line tool that audits a DJ music library, finds copies of the same song, decides which copy to keep, and moves the extra copies to an archive folder with an undo log. The scan only reads the library. Nothing is ever deleted.

I first wrote these as one-off scripts to audit my own library on an external drive. This version turns them into one tested package. Personal names and folders now go in a rules file instead of the code, and a made-up demo library lets anyone try it.

**What it does**

- Walks a folder or drive and skips macOS `._` copies and `.DS_Store` files.
- Reads tags (artist, title, genre, length, bitrate) with [mutagen](https://mutagen.readthedocs.io/).
- Labels each file as a song, your own set, a sound effect, or a possible recorded set.
- Grades audio quality, and flags files that claim a high bitrate but are too small to have one.
- Labels each file Clean, Explicit or Unknown. It says Unknown rather than guess.
- Flags files from converter or download sites, and files whose tags do not match the file name.
- Reads play counts, ratings, BPM and key from a Rekordbox collection XML export.
- Groups copies of the same song and decides each group with an ordered list of rules.
- Writes a Markdown report and an optional CSV of every decision.
- Moves extra copies to an archive folder only when asked, and can put them all back.

## How it fits together

```mermaid
flowchart LR
    lib[("Music folder<br/>(read only)")]
    rb["Rekordbox<br/>XML export"]
    rules["rules.toml<br/>(your names, folders)"]
    scan["djlib scan"]
    dbf[("library.db<br/>SQLite")]
    dupes["djlib dupes"]
    rep["djlib report"]
    md["report.md"]
    csvf["decisions.csv"]
    arc["djlib archive<br/>(preview)"]
    apply["djlib archive --apply"]
    folder[("Archive folder")]
    log["Undo log<br/>(JSON lines)"]
    undo["djlib undo"]

    lib --> scan
    rb --> scan
    rules --> scan
    scan --> dbf
    dbf --> dupes
    rules --> dupes
    dupes --> dbf
    dupes --> csvf
    dbf --> rep --> md
    dbf --> arc --> apply
    apply --> folder
    apply --> log
    log --> undo
    undo --> lib

    classDef store fill:#dbeafe,stroke:#1d4ed8,color:#1f1f1f
    classDef step fill:#dcfce7,stroke:#15803d,color:#1f1f1f
    classDef input fill:#fef3c7,stroke:#b45309,color:#1f1f1f
    classDef change fill:#fee2e2,stroke:#b91c1c,color:#1f1f1f
    class lib,dbf,folder store
    class scan,dupes,rep,arc step
    class rb,rules,md,csvf,log input
    class apply,undo change
```

Green steps only read the library. Red steps move files, and only when you run them.

## What each file is

Length matters more than words. A four-minute song called "Drop It" is a song, and a remix released as a single is a song unless it is as long as a set.

```mermaid
flowchart TD
    start(["Audio file"]) --> self{"Name has one of your<br/>self_made_terms or an<br/>event word?"}
    self -- yes --> SM["SELF_MADE<br/>(never grouped)"]
    self -- no --> long{"15 minutes or longer?<br/>(or over 60 MB with<br/>no length)"}
    long -- yes --> SM
    long -- no --> sfx{"Named as an effect?<br/>(sfx, air horn, dj drop)"}
    sfx -- yes --> SO["SOUND"]
    sfx -- no --> weak{"Effect word (loop, riser)<br/>and 60 seconds or less?"}
    weak -- yes --> SO
    weak -- no --> mix{"9 minutes or longer and<br/>a word like concert<br/>or live set?"}
    mix -- yes --> PM["POSSIBLE_MIX<br/>(review)"]
    mix -- no --> MS["MAIN_SONG"]

    classDef song fill:#dcfce7,stroke:#15803d,color:#1f1f1f
    classDef mine fill:#e0e7ff,stroke:#4338ca,color:#1f1f1f
    classDef sound fill:#fef3c7,stroke:#b45309,color:#1f1f1f
    classDef review fill:#fee2e2,stroke:#b91c1c,color:#1f1f1f
    class MS song
    class SM mine
    class SO sound
    class PM review
```

Every threshold and word list is a rule you can change (see [Rules](#rules)).

## How duplicates are decided

Songs and possible mixes are grouped by first credited artist and title. "Artist, Guest", "Artist feat. Guest" and "Artist & Guest" count as the same artist. "Song (feat. Guest)" and "Song (Clean)" count as the same title as "Song", but "Song (Remix)" does not. Each group then goes through these rules in order. The first rule that applies decides the whole group.

```mermaid
flowchart TD
    g(["Group of 2+ copies"]) --> r1{"Has a Clean and<br/>an Explicit copy?"}
    r1 -- yes --> k1["Keep every copy<br/>(clean-explicit)"]
    r1 -- no --> r2{"A copy matches your<br/>own_edit_terms?"}
    r2 -- yes --> k2["Keep every edit copy and any played copy<br/>Archive the rest (own-edit)"]
    r2 -- no --> r3{"Any copy played in<br/>Rekordbox, or in a<br/>keep_folders folder?"}
    r3 -- yes --> k3["Keep those copies<br/>Archive the rest (played / keep-folder)"]
    r3 -- no --> r5{"One copy has better<br/>quality, then bitrate,<br/>then format?"}
    r5 -- yes --> k5["Keep the best copy<br/>Archive the rest (best-copy)"]
    r5 -- no --> r6{"Every copy is the<br/>same encode?"}
    r6 -- yes --> k6["Keep the largest file with<br/>the shortest name (identical)"]
    r6 -- no --> k7["Mark for review<br/>(manual)"]

    classDef keep fill:#dcfce7,stroke:#15803d,color:#1f1f1f
    classDef ask fill:#fee2e2,stroke:#b91c1c,color:#1f1f1f
    class k1,k2,k3,k5,k6 keep
    class k7 ask
```

When the quality and bitrate are equal, MP3 wins over FLAC, WAV and AIFF, which win over M4A, because MP3 plays on every DJ player. A kept copy that came from a converter site gets a `check-ending` flag, because those files sometimes have dead air or noise at the end.

## Archive and undo

```mermaid
sequenceDiagram
    actor You
    participant CLI as djlib
    participant DB as library.db
    participant Lib as Music folder
    participant Arc as Archive folder
    participant Log as Undo log

    You->>CLI: djlib archive --db library.db --to Archive
    CLI->>DB: read copies marked "archive"
    CLI-->>You: list of moves (nothing changed)
    You->>CLI: same command with --apply
    loop each copy
        CLI->>Lib: file still there, same size as at scan?
        alt changed, missing, or already in the archive
            CLI-->>You: skipped, with the reason
        else unchanged
            CLI->>Arc: move file (same subfolders)
            CLI->>Log: append source, target, size, time
        end
    end
    You->>CLI: djlib undo --log djlib-moves.jsonl
    CLI->>Log: read moves, newest first
    CLI->>Lib: move each file back unless a file is already there
```

Safety rules in the code:

- The scan refuses to write its database inside the library folder.
- `archive` lists moves and stops unless you add `--apply`.
- A file is skipped if it is missing, changed size since the scan, or already exists in the archive.
- An archive folder inside the library must be one the scan skips (`_ARCHIVE` by default), so archived copies are not counted again.
- `undo` never overwrites a file that is now at the original place.
- Rekordbox XML is parsed with [defusedxml](https://github.com/tiran/defusedxml), which refuses entity tricks in XML files.

## Try it

Needs Python 3.11 or newer.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -e .
djlib demo ./demo
```

`djlib demo` builds a small made-up library (generated silence, invented artist names, 21 audio files, a Rekordbox export and a rules file), then runs the scan, the duplicate rules and the report. This is its real output:

```text
Demo library: demo/library (21 audio files).
6 duplicate groups, 5 copies marked to archive.
Report: demo/report.md
Try: djlib archive --db demo/library.db --to demo/archive
```

Each duplicate rule decides one group in the demo:

| Rule | Kept | Archived |
|---|---|---|
| clean-explicit | `Sample Singer - Sunrise (Clean).wav`, `Sample Singer - Sunrise.wav` | none |
| own-edit | `Edits/Test Duo - Afterglow (DJ Demo Edit).wav` | `Test Duo - Afterglow.wav` |
| played | `Demo Artist - Night Drive.wav` (5 plays) | `Downloads/Demo Artist - Night Drive (1).wav` |
| keep-folder | `Kids Party/Fixture Band - Party Song.wav` | `Fixture Band - Party Song.wav` |
| best-copy | `Mock Trio - Low Tide (hq).wav` (higher bitrate) | `Mock Trio - Low Tide.wav` |
| identical | `Example Crew - Weekend.wav` | `Example Crew - Weekend copy.wav` |

Part of the generated `report.md`:

```text
| Kind | Count | Share |
|---|---|---|
| MAIN_SONG | 16 | 76.2% |
| SELF_MADE | 2 | 9.5% |
| SOUND | 2 | 9.5% |
| POSSIBLE_MIX | 1 | 4.8% |

| Check | Count |
|---|---|
| Files from converter or download sites | 1 |
| Tags that disagree with the file name | 1 |
| Byte-identical groups (extra copies) | 3 (3) |
```

## Use it on your library

```bash
cp rules.example.toml my-rules.toml      # add your DJ name, edit tags, protected folders
djlib scan "/Volumes/MyDrive" --db ~/djlib/library.db --rekordbox ~/rekordbox.xml --rules my-rules.toml
djlib dupes --db ~/djlib/library.db --rules my-rules.toml --csv ~/djlib/decisions.csv
djlib report --db ~/djlib/library.db --out ~/djlib/report.md
djlib archive --db ~/djlib/library.db --to "/Volumes/MyDrive/_ARCHIVE" --rules my-rules.toml
```

Read `decisions.csv` and the preview before you add `--apply`. To get the Rekordbox file, use File > Export Collection in xml format. Run `scan` again after archiving, so the database matches the drive.

| Command | Changes files? | What it does |
|---|---|---|
| `scan` | No | Reads the library into a SQLite database. Replaces any earlier scan in that database. |
| `dupes` | No | Groups copies and writes a decision for each one to the database (and CSV). |
| `report` | No | Writes a Markdown summary. |
| `archive` | Only with `--apply` | Moves copies marked `archive`, logging each move. |
| `undo` | Yes | Moves logged files back, newest first. |
| `demo` | Only in the folder you give it | Builds the demo library and runs scan, dupes and report. |

Options worth knowing: `scan --no-tags` skips tag reading, and `scan --no-hash` skips the byte-identical check (it reads the first and last 1 MB of each file). Both make a large drive faster.

## Rules

All rules have defaults in [`src/djlib/config.py`](src/djlib/config.py). A TOML file overrides any of them; unknown names are rejected so a typo does not pass silently. See [`rules.example.toml`](rules.example.toml).

| Rule | Default | Used for |
|---|---|---|
| `self_made_terms` | year end mix, my mix | Names that mark your own sets |
| `own_edit_terms` | none | Artist or file name text that marks your edit of a song |
| `keep_folders` | none | Folder names whose copies are always kept |
| `skip_dirs` | `_ARCHIVE` and macOS system folders | Folders the scan does not enter |
| `mix_minutes` / `possible_mix_minutes` | 15 / 9 | Set length, and the "review" zone |
| `sound_max_seconds` | 60 | Longest clip that a weak effect word can make a sound |
| `download_terms` | y2mate, spotidownloader and others | Converter or download site names |

## Project layout

```text
src/djlib/
  cli.py        command line
  scan.py       walks the folder (read only) and fills the database
  classify.py   kind, quality, clean/explicit, download and mismatch checks (pure functions)
  textnorm.py   artist and title matching
  tags.py       mutagen tag reading
  rekordbox.py  Rekordbox XML reading
  dupes.py      grouping and the keep rules
  archive.py    preview, move and undo
  report.py     Markdown report
  demo.py       made-up demo library
tests/          pytest, 100 tests
```

## Tests and checks

```bash
pip install -r requirements-dev.txt -e .
ruff check src tests && ruff format --check src tests
pytest            # fails under 90% coverage; currently 99%
```

The tests build real folders in a temporary directory, so the scan, archive and undo steps run against real files. GitHub Actions runs the same lint and tests on Python 3.11 and 3.13, plus Semgrep, Trivy and a gitleaks scan of the full history. Every action is pinned to a commit SHA, and the Trivy and gitleaks downloads are checked against their SHA-256 sums. Dependabot keeps the pins current.

## Cost and teardown

It runs on your computer and uses no cloud services, so there is nothing to pay for or tear down. To remove it, delete the virtual environment, the database and any report files. To put archived files back, run `djlib undo` with the log before deleting it.

## Limits

- Grouping uses tags and file names, not audio fingerprints, so a file with wrong tags lands in the wrong group. The mismatch check points at these files.
- The quality grade comes from format and bitrate. A lossy file converted to a lossless format looks "Excellent".
- Clean or explicit labels come only from tags and names; most files without either stay Unknown.
- The tool moves files but does not update Rekordbox. Relocate or remove moved tracks in Rekordbox afterwards.
- It has been tested on macOS. Paths in the code are not macOS-specific, but Windows has not been tested.

## License

MIT. See [LICENSE](LICENSE).
