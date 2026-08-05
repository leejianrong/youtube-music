"""The metadata heuristics.

Heuristics are the code most likely to regress silently, because a bad guess still
produces a plausible-looking string. Each rule here gets a case.
"""

from __future__ import annotations

from typing import Any

import pytest

from ymdl.metadata import clean_channel, clean_title, meta_from_info, split_artist_title


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Song Name (Official Video)", "Song Name"),
        ("Song Name (Official Music Video)", "Song Name"),
        ("Song Name [Official Audio]", "Song Name"),
        ("Song Name (Lyrics)", "Song Name"),
        ("Song Name (Lyric Video)", "Song Name"),
        ("【MV】Song Name", "Song Name"),
        ("Song Name (4K)", "Song Name"),
        ("Song Name (HD)", "Song Name"),
        ("Song Name - Official Video", "Song Name"),
        ("Song Name | Official Audio", "Song Name"),
        ("Song Name (Visualizer)", "Song Name"),
        ("Song Name (Colour Coded Lyrics)", "Song Name"),
    ],
)
def test_promotional_noise_is_stripped(raw: str, expected: str) -> None:
    assert clean_title(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "Song Name (Reprise)",
        "Song Name (feat. Another Artist)",
        "Song Name (Acoustic)",
        "Song Name (Live at Somewhere)",
        "Song Name (Remix)",
        "Song Name (2024 Remaster)",
    ],
)
def test_meaningful_parentheticals_survive(raw: str) -> None:
    """These are part of the song's identity, not marketing. Losing them merges
    genuinely different recordings into one name."""
    assert clean_title(raw) == raw


def test_cleaning_never_returns_an_empty_title() -> None:
    # A title that is nothing but noise must fall back to the original rather than "".
    assert clean_title("(Official Video)") == "(Official Video)"


def test_topic_channel_suffix_is_removed() -> None:
    # YouTube Music's auto-generated artist channels are all named this way.
    assert clean_channel("Some Artist - Topic") == "Some Artist"


def test_vevo_suffix_is_removed() -> None:
    assert clean_channel("SomeArtistVEVO") == "SomeArtist"


def test_short_names_ending_in_vevo_are_left_alone() -> None:
    assert clean_channel("Vevo") == "Vevo"


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Some Artist - Some Song", ("Some Artist", "Some Song")),
        ("Some Artist – Some Song", ("Some Artist", "Some Song")),  # en dash
        ("Some Artist — Some Song", ("Some Artist", "Some Song")),  # em dash
        # Only the first separator splits, so a suffixed title stays intact.
        ("Some Artist - Some Song - Live", ("Some Artist", "Some Song - Live")),
    ],
)
def test_artist_title_splitting(title: str, expected: tuple[str, str]) -> None:
    assert split_artist_title(title) == expected


@pytest.mark.parametrize(
    "title",
    [
        "No Separator Here",
        "Hyphenated-Word Without Spaces",
        "- leading dash",
        "trailing dash -",
    ],
)
def test_non_splittable_titles_return_none(title: str) -> None:
    assert split_artist_title(title) is None


def test_youtube_music_fields_win_over_the_video_title() -> None:
    """When YouTube Music supplies proper fields, use them and ignore the title.

    This is the highest-quality source available and must take precedence over any
    guessing.
    """
    info: dict[str, Any] = {
        "title": "Real Song (Official Video) [4K]",
        "track": "Real Song",
        "artist": "Real Artist",
        "album": "Real Album",
        "uploader": "RealArtistVEVO",
    }
    assert meta_from_info(info) == ("Real Song", "Real Artist", "Real Album")


def test_title_is_split_when_no_structured_fields_exist() -> None:
    info: dict[str, Any] = {
        "title": "Some Artist - Some Song (Official Video)",
        "uploader": "Some Random Channel",
    }
    assert meta_from_info(info) == ("Some Song", "Some Artist", None)


def test_channel_becomes_the_artist_when_the_title_cannot_be_split() -> None:
    info: dict[str, Any] = {
        "title": "Just A Song Name (Official Audio)",
        "uploader": "Some Artist - Topic",
    }
    assert meta_from_info(info) == ("Just A Song Name", "Some Artist", None)


def test_missing_everything_still_produces_usable_values() -> None:
    title, artist, album = meta_from_info({})
    assert title
    assert artist
    assert album is None


def test_multiple_artists_are_kept_verbatim() -> None:
    """Guessing which of several credited artists is 'primary' gets it wrong often
    enough that keeping the full credit is the better default."""
    info: dict[str, Any] = {"title": "x", "track": "Song", "artist": "A, B & C"}
    assert meta_from_info(info)[1] == "A, B & C"
