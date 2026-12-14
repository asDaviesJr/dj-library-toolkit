"""Rules that control classification and duplicate decisions.

Every rule has a default. A TOML file can override any of them, so personal
names, folders and thresholds stay out of the code.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, fields, replace
from pathlib import Path


@dataclass(frozen=True)
class Rules:
    # File names that mark your own recordings (sets, mixes). Never grouped as duplicates.
    self_made_terms: tuple[str, ...] = ("year end mix", "yearend mix", "my mix")
    personal_event_terms: tuple[str, ...] = ("memorial", "congratulations", "wedding of")
    # Names that mean "sound effect" at any length.
    sound_name_terms: tuple[str, ...] = (
        "sfx",
        "sound effect",
        "sound fx",
        "efx",
        "air horn",
        "airhorn",
        "dj drop",
        "drop sample",
    )
    # Words that mean "sound effect" only when the clip is short.
    sound_weak_terms: tuple[str, ...] = (
        "drop",
        "loop",
        "transition",
        "riser",
        "sweep",
        "siren",
        "horn",
        "gong",
        "explosion",
        "laser",
    )
    # Words that suggest a recorded set when the file is long but under mix_minutes.
    ambiguous_mix_terms: tuple[str, ...] = (
        "concert",
        "live set",
        "live mix",
        "megamix",
        "mega mix",
        "mixtape",
        "playlist",
    )
    # Signs that a file came from a converter or download site.
    download_terms: tuple[str, ...] = (
        "spotidownloader",
        "spotidown",
        "spotify-downloader",
        "spotimate",
        "downloader",
        "youtube",
        "ytmp3",
        "y2mate",
        "cnvmp3",
        "tubidy",
        "savefrom",
        "free download",
        "320kbps",
    )
    # Artist or file name text that marks your own edit of a song. Every copy is kept.
    own_edit_terms: tuple[str, ...] = ()
    # Folder name text whose copies are always kept (for example a clean-only folder).
    keep_folders: tuple[str, ...] = ()
    # Folder names the scan does not enter.
    skip_dirs: tuple[str, ...] = (
        "_ARCHIVE",
        ".Trashes",
        ".Spotlight-V100",
        ".fseventsd",
        ".TemporaryItems",
    )
    mix_minutes: float = 15
    possible_mix_minutes: float = 9
    sound_max_seconds: float = 60
    mix_size_mb: float = 60
    hash_sample_mb: float = 1


def load_rules(path: str | Path | None) -> Rules:
    """Return default rules, overridden by the TOML file at path if given."""
    rules = Rules()
    if path is None:
        return rules
    with open(path, "rb") as fh:
        data = tomllib.load(fh)

    known = {f.name: f for f in fields(Rules)}
    unknown = sorted(set(data) - set(known))
    if unknown:
        raise ValueError(f"Unknown rule(s) in {path}: {', '.join(unknown)}")

    changes: dict[str, object] = {}
    for name, value in data.items():
        default = getattr(rules, name)
        if isinstance(default, tuple):
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                raise ValueError(f"Rule {name} must be a list of strings")
            # skip_dirs are folder names and keep their case; terms are compared lower case.
            changes[name] = tuple(value) if name == "skip_dirs" else tuple(v.lower() for v in value)
        else:
            if isinstance(value, bool) or not isinstance(value, int | float) or value <= 0:
                raise ValueError(f"Rule {name} must be a positive number")
            changes[name] = float(value)
    return replace(rules, **changes)
