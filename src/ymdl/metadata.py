"""Turning a YouTube video's fields into something worth writing into a tag.

A YouTube title is not metadata. It is marketing: ``【MV】Song Name (Official Music
Video) 4K``. These heuristics get most rows close enough that you only correct the
occasional one in the table, instead of every single one.

Everything here is a pure function over dictionaries, so it is all covered by the fast
test layer — which matters, because heuristics are exactly the kind of code that quietly
regresses.
"""

from __future__ import annotations

import re
from typing import Any

# Bracketed or parenthesised noise. Anchored on the marker words so a legitimate
# parenthetical such as "(Reprise)" or "(feat. Someone)" survives.
_NOISE_MARKERS = (
    r"official\s*(music\s*)?(video|audio|lyric\s*video|visualizer)?",
    r"m/?v",
    r"lyrics?(\s*video)?",
    r"audio",
    r"visuali[sz]er",
    r"hd|hq|4k|8k|1080p|720p",
    r"full\s*(album|song|version)",
    r"free\s*download",
    r"colou?r\s*coded(\s*lyrics?)?",
    r"eng\s*sub(bed)?",
)
_NOISE = re.compile(
    r"[\(\[\{【〖]\s*(?:" + "|".join(_NOISE_MARKERS) + r")\s*[\)\]\}】〗]",
    re.IGNORECASE,
)

# The same noise as a trailing bare suffix: "Song Name - Official Video".
_TRAILING_NOISE = re.compile(
    r"\s*[-–—|]\s*(?:" + "|".join(_NOISE_MARKERS) + r")\s*$",
    re.IGNORECASE,
)

# YouTube Music's auto-generated per-artist channels.
_TOPIC_SUFFIX = re.compile(r"\s*-\s*topic$", re.IGNORECASE)
_VEVO_SUFFIX = re.compile(r"vevo$", re.IGNORECASE)

# Any of these dashes can separate artist from title, and the spacing is inconsistent.
_SPLIT = re.compile(r"\s+[-–—]\s+")

_UNKNOWN_ARTIST = "Unknown Artist"


def clean_title(title: str) -> str:
    """Strip promotional noise from a video title."""
    cleaned = _NOISE.sub("", title)
    cleaned = _TRAILING_NOISE.sub("", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    # Left behind when the noise was the whole tail: "Song Name -" or "Song ()".
    cleaned = cleaned.strip().rstrip("-–—|").strip()
    return cleaned or title.strip()


def clean_channel(name: str) -> str:
    """Turn a channel name into a plausible artist name."""
    name = _TOPIC_SUFFIX.sub("", name.strip())
    # "AdeleVEVO" -> "Adele", but leave a genuine one-word name that merely ends in
    # those letters alone by requiring something before the suffix.
    if len(name) > 4:
        name = _VEVO_SUFFIX.sub("", name)
    return name.strip()


def split_artist_title(title: str) -> tuple[str, str] | None:
    """Split ``"Artist - Title"`` into its parts, or ``None`` if it isn't that shape.

    Only splits on the *first* separator, so ``"Artist - Song - Live"`` yields
    ``("Artist", "Song - Live")``, which is nearly always the right reading.
    """
    parts = _SPLIT.split(title, maxsplit=1)
    if len(parts) != 2:
        return None
    artist, song = parts[0].strip(), parts[1].strip()
    if not artist or not song:
        return None
    return artist, song


def meta_from_info(info: dict[str, Any]) -> tuple[str, str, str | None]:
    """Derive ``(title, artist, album)`` from a yt-dlp info dictionary.

    Preference order, best source first:

    1. yt-dlp's ``track``/``artist``/``album`` fields, which it populates from YouTube
       Music's own metadata and are already correctly separated.
    2. Splitting an ``Artist - Title`` video title.
    3. The cleaned video title plus the cleaned channel name.
    """
    raw_title = str(info.get("title") or "").strip()
    album = info.get("album")
    album = str(album).strip() if album else None

    track = info.get("track")
    artist = info.get("artist") or info.get("creator")
    if track and artist:
        # Multiple artists arrive comma- or slash-separated; keep them as-is rather than
        # guessing which one is primary.
        return str(track).strip(), str(artist).strip(), album

    channel = str(info.get("uploader") or info.get("channel") or "").strip()

    if track:
        return str(track).strip(), clean_channel(channel) or _UNKNOWN_ARTIST, album

    cleaned = clean_title(raw_title)

    if artist:
        return cleaned, str(artist).strip(), album

    if split := split_artist_title(cleaned):
        split_artist, split_title = split
        return split_title, split_artist, album

    return cleaned or "untitled", clean_channel(channel) or _UNKNOWN_ARTIST, album
