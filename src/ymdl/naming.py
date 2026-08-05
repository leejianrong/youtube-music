"""Turning a song into a filename that survives every filesystem it will touch.

These files get copied from Linux to an Android phone over MTP, and possibly through a
FAT32 SD card on the way. FAT32 is the strictest link in that chain, so its rules win.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

_ILLEGAL = re.compile(r'[/\\:*?"<>|\x00-\x1f\x7f]')
_WHITESPACE = re.compile(r"\s+")

# Reserved on Windows, and MTP stacks inherit the restriction often enough to matter.
_RESERVED = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)

# Leaves room for a " (2)" collision suffix and a ".opus" extension inside the 255-byte
# limit that both ext4 and FAT32 long names impose.
MAX_STEM = 180


def sanitise(text: str) -> str:
    """Reduce arbitrary text to a safe filename component.

    Non-ASCII characters are kept — Android handles them, and stripping them would
    mangle every non-English artist name into unreadable soup.
    """
    # NFC first: some YouTube titles arrive with decomposed accents, which would
    # otherwise produce two byte-different filenames that look identical.
    text = unicodedata.normalize("NFC", text)

    # Whitespace first, control characters second. The illegal-character class covers
    # C0 controls, which includes tab and newline — deleting those before collapsing
    # would join the words either side of them ("too\tmany" -> "toomany").
    text = _WHITESPACE.sub(" ", text)
    text = _ILLEGAL.sub("", text)
    text = _WHITESPACE.sub(" ", text).strip()

    # A trailing dot or space is silently dropped by Windows and some MTP stacks, which
    # turns "Song ." and "Song" into a surprise collision.
    text = text.rstrip(". ")

    if text.upper() in _RESERVED:
        text = f"_{text}"

    if len(text) > MAX_STEM:
        text = text[:MAX_STEM].rstrip(". ")

    return text or "untitled"


def track_basename(artist: str, title: str) -> str:
    """Build the extension-less filename for a song: ``Artist - Title``."""
    artist_part = sanitise(artist)
    title_part = sanitise(title)
    return sanitise(f"{artist_part} - {title_part}")


def unique_path(directory: Path, basename: str, suffix: str) -> Path:
    """Return a path in ``directory`` that does not exist yet.

    Two different videos legitimately share ``Artist - Title`` — a remaster, a live
    version, a re-upload. Appending a counter keeps both rather than letting the second
    download destroy the first.
    """
    candidate = directory / f"{basename}{suffix}"
    if not candidate.exists():
        return candidate

    for n in range(2, 1000):
        candidate = directory / f"{basename} ({n}){suffix}"
        if not candidate.exists():
            return candidate

    raise RuntimeError(f"could not find a free filename for {basename!r} after 999 tries")
