"""Build a small made-up library to try the tool on.

The audio is generated silence (8-bit mono WAV at a low sample rate) so the demo
is small and contains no music. Artist and song names are invented.
"""

from __future__ import annotations

import urllib.parse
import wave
from pathlib import Path

from mutagen.id3 import TCON, TIT2, TPE1, TXXX
from mutagen.wave import WAVE

RULES_TOML = """\
# Rules for the demo library. Copy this file and change it for your own library.
own_edit_terms = ["dj demo"]
keep_folders = ["kids party"]
"""

# (relative path, seconds, sample rate, artist, title, genre, advisory)
DEMO_TRACKS = [
    ("Demo Artist - Night Drive.wav", 3, 2000, "Demo Artist", "Night Drive", "House", None),
    ("Downloads/Demo Artist - Night Drive (1).wav", 3, 2000, "Demo Artist", "Night Drive", "House", None),
    ("Sample Singer - Sunrise (Clean).wav", 3, 2000, "Sample Singer", "Sunrise (Clean)", "Pop", None),
    ("Sample Singer - Sunrise.wav", 3, 2000, "Sample Singer", "Sunrise", "Pop", "1"),
    ("Example Crew - Weekend.wav", 3, 2000, "Example Crew", "Weekend", "Afrobeats", None),
    ("Example Crew - Weekend copy.wav", 3, 2000, "Example Crew", "Weekend", "Afrobeats", None),
    ("Test Duo - Afterglow.wav", 3, 2000, "Test Duo", "Afterglow", "Dancehall", None),
    (
        "Edits/Test Duo - Afterglow (DJ Demo Edit).wav",
        3,
        2000,
        "Test Duo, DJ Demo",
        "Afterglow",
        "Dancehall",
        None,
    ),
    ("Kids Party/Fixture Band - Party Song.wav", 3, 2000, "Fixture Band", "Party Song", "Pop", None),
    ("Fixture Band - Party Song.wav", 3, 2000, "Fixture Band", "Party Song", "Pop", None),
    ("Mock Trio - Low Tide.wav", 3, 2000, "Mock Trio", "Low Tide", "Reggae", None),
    ("Mock Trio - Low Tide (hq).wav", 3, 4000, "Mock Trio", "Low Tide", "Reggae", None),
    ("Demo Artist - Drop The Beat.wav", 70, 2000, "Demo Artist", "Drop The Beat", "Hip Hop", None),
    ("y2mate.com - Night Owl - Midnight.wav", 3, 2000, "Night Owl", "Midnight", "", None),
    ("Alpha Band - Blue Sky.wav", 3, 2000, "Omega Group", "Red Moon", "Rock", None),
    ("Untagged Song.wav", 3, 2000, None, None, None, None),
    ("Sets/Year End Mix 2026.wav", 16 * 60, 2000, "Me", "Year End Mix 2026", "", None),
    ("Sets/Saturday Live Set Recording.wav", 16 * 60, 2000, "Me", "Saturday", "", None),
    ("Sets/Summer Concert.wav", 10 * 60, 2000, "Various", "Summer Concert", "", None),
    ("Sounds/Air Horn SFX.wav", 2, 2000, None, None, None, None),
    ("Sounds/Crowd Loop.wav", 4, 2000, None, None, None, None),
]

PLAY_COUNTS = {
    "Demo Artist - Night Drive.wav": 5,
    "Sample Singer - Sunrise.wav": 2,
    "Mock Trio - Low Tide.wav": 0,
}


def _write_wav(path: Path, seconds: float, rate: int) -> None:
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(1)
        out.setframerate(rate)
        out.writeframes(b"\x80" * int(seconds * rate))


def _tag(path: Path, artist: str | None, title: str | None, genre: str | None, advisory: str | None) -> None:
    if not any((artist, title, genre, advisory)):
        return
    audio = WAVE(path)
    audio.add_tags()
    if artist:
        audio.tags.add(TPE1(encoding=3, text=[artist]))
    if title:
        audio.tags.add(TIT2(encoding=3, text=[title]))
    if genre:
        audio.tags.add(TCON(encoding=3, text=[genre]))
    if advisory:
        audio.tags.add(TXXX(encoding=3, desc="ITUNESADVISORY", text=[advisory]))
    audio.save()


def _rekordbox_xml(library: Path) -> str:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<DJ_PLAYLISTS Version="1.0.0">']
    lines.append(f'  <COLLECTION Entries="{len(PLAY_COUNTS)}">')
    for track_id, (name, plays) in enumerate(PLAY_COUNTS.items(), start=1):
        location = "file://localhost" + urllib.parse.quote(str((library / name).resolve()))
        lines.append(
            f'    <TRACK TrackID="{track_id}" Name="" Artist="" PlayCount="{plays}" '
            f'Rating="153" AverageBpm="120.00" Tonality="8A" Location="{location}"/>'
        )
    lines += [
        "  </COLLECTION>",
        "  <PLAYLISTS>",
        '    <NODE Type="0" Name="ROOT" Count="1">',
        '      <NODE Name="Warm up" Type="1" KeyType="0" Entries="1"><TRACK Key="1"/></NODE>',
        "    </NODE>",
        "  </PLAYLISTS>",
        "</DJ_PLAYLISTS>",
    ]
    return "\n".join(lines) + "\n"


def build_demo(out_dir: str | Path) -> dict[str, Path]:
    """Create library/, rekordbox.xml and rules.toml under out_dir."""
    out = Path(out_dir)
    library = out / "library"
    if library.exists() and any(library.iterdir()):
        raise ValueError(f"{library} already has files; pick an empty folder")
    library.mkdir(parents=True, exist_ok=True)

    for rel, seconds, rate, artist, title, genre, advisory in DEMO_TRACKS:
        path = library / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        _write_wav(path, seconds, rate)
        _tag(path, artist, title, genre, advisory)

    (library / "._Demo Artist - Night Drive.wav").write_bytes(b"\x00" * 16)
    (library / ".DS_Store").write_bytes(b"\x00" * 16)
    (library / "cover.jpg").write_bytes(b"not a real image")

    xml_path = out / "rekordbox.xml"
    xml_path.write_text(_rekordbox_xml(library), encoding="utf-8")
    rules_path = out / "rules.toml"
    rules_path.write_text(RULES_TOML, encoding="utf-8")
    return {"library": library, "rekordbox": xml_path, "rules": rules_path}
