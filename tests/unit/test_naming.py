"""Filename safety and collision handling.

These files travel from ext4 to an Android phone, possibly across FAT32. A filename that
is legal here and illegal there fails at copy time, long after the download, which is the
worst possible moment to find out.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ymdl.naming import MAX_STEM, sanitise, track_basename, unique_path


@pytest.mark.parametrize("char", ["/", "\\", ":", "*", "?", '"', "<", ">", "|"])
def test_filesystem_reserved_characters_are_removed(char: str) -> None:
    assert char not in sanitise(f"before{char}after")


def test_no_control_characters_survive() -> None:
    result = sanitise("a\x00b\x1fc\x7fd\x08e")
    assert not any(ord(c) < 0x20 or ord(c) == 0x7F for c in result)


def test_separator_controls_become_spaces_rather_than_gluing_words() -> None:
    """Tab and the C0 separators are word boundaries, not noise.

    Deleting them outright would turn "too\tmany" into "toomany", which is worse than
    either keeping or spacing them.
    """
    assert sanitise("too\tmany") == "too many"
    assert sanitise("a\x1fb") == "a b"


def test_junk_controls_are_deleted_outright() -> None:
    assert sanitise("a\x00b\x7fc") == "abc"


def test_whitespace_is_collapsed_and_trimmed() -> None:
    assert sanitise("  too   many\t\tspaces  ") == "too many spaces"


def test_non_ascii_is_preserved() -> None:
    """Stripping accents would mangle most non-English artist names."""
    assert sanitise("Björk — Jóga") == "Björk — Jóga"
    assert sanitise("坂本龍一") == "坂本龍一"


def test_decomposed_and_composed_accents_normalise_together() -> None:
    """Two byte-different spellings of the same name must produce one filename.

    Otherwise the same artist silently splits across two identical-looking names.
    """
    composed = sanitise("Björk")  # ö as one code point
    decomposed = sanitise("Björk")  # o + combining diaeresis
    assert composed == decomposed


def test_trailing_dot_and_space_are_stripped() -> None:
    # Windows and several MTP stacks silently drop these, turning two distinct names
    # into an accidental collision.
    assert sanitise("Song Name .") == "Song Name"
    assert sanitise("Song Name ") == "Song Name"


def test_windows_reserved_names_are_escaped() -> None:
    assert sanitise("CON") == "_CON"
    assert sanitise("com1") == "_com1"


def test_empty_input_yields_a_usable_name() -> None:
    assert sanitise("") == "untitled"
    assert sanitise("///") == "untitled"


def test_overlong_names_are_truncated_with_room_to_spare() -> None:
    result = sanitise("x" * 500)
    assert len(result) == MAX_STEM
    # Must leave space for a " (2)" suffix and ".opus" inside a 255-byte limit.
    assert len(result) + len(" (99)") + len(".opus") < 255


def test_basename_is_artist_then_title() -> None:
    assert track_basename("Some Artist", "Some Song") == "Some Artist - Some Song"


def test_basename_survives_a_slash_in_the_title() -> None:
    # A slash would otherwise create a phantom subdirectory.
    assert track_basename("A/B", "C/D") == "AB - CD"


def test_unique_path_returns_the_plain_name_when_free(tmp_path: Path) -> None:
    assert unique_path(tmp_path, "Song", ".opus") == tmp_path / "Song.opus"


def test_unique_path_appends_a_counter_rather_than_overwriting(tmp_path: Path) -> None:
    """Two different videos legitimately share Artist - Title: a remaster, a live cut.

    Overwriting would destroy the first download with no warning.
    """
    (tmp_path / "Song.opus").write_bytes(b"first")
    second = unique_path(tmp_path, "Song", ".opus")
    assert second == tmp_path / "Song (2).opus"

    second.write_bytes(b"second")
    assert unique_path(tmp_path, "Song", ".opus") == tmp_path / "Song (3).opus"
    # The original is untouched.
    assert (tmp_path / "Song.opus").read_bytes() == b"first"
