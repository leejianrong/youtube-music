"""URL canonicalisation — the basis of deduplication.

If two URL shapes for the same song produce different ids, the library gets duplicate
rows and downloads the same file twice. That makes this the load-bearing pure function in
the project.
"""

from __future__ import annotations

import pytest

from ymdl.urls import clean_url_lines, extract_video_id, is_playlist

VIDEO_ID = "dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "url",
    [
        VIDEO_ID,
        f"https://www.youtube.com/watch?v={VIDEO_ID}",
        f"http://youtube.com/watch?v={VIDEO_ID}",
        f"https://youtu.be/{VIDEO_ID}",
        f"youtu.be/{VIDEO_ID}",
        f"https://music.youtube.com/watch?v={VIDEO_ID}",
        f"https://m.youtube.com/watch?v={VIDEO_ID}",
        f"https://www.youtube.com/embed/{VIDEO_ID}",
        f"https://www.youtube.com/shorts/{VIDEO_ID}",
        f"https://www.youtube.com/live/{VIDEO_ID}",
        f"https://www.youtube-nocookie.com/embed/{VIDEO_ID}",
        # Query noise: a playlist queue, a timestamp, a tracking tag.
        f"https://music.youtube.com/watch?v={VIDEO_ID}&list=RDAMVM123&index=1",
        f"https://www.youtube.com/watch?v={VIDEO_ID}&t=42s",
        f"https://www.youtube.com/watch?v={VIDEO_ID}&si=abcdef",
        f"  https://youtu.be/{VIDEO_ID}  ",
    ],
)
def test_every_url_shape_collapses_to_one_id(url: str) -> None:
    assert extract_video_id(url) == VIDEO_ID


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "not a url",
        "https://example.com/watch?v=dQw4w9WgXcQ",  # right shape, wrong host
        "https://www.youtube.com/watch?v=tooshort",
        "https://www.youtube.com/watch?v=this-id-is-far-too-long",
        "https://www.youtube.com/",
        "https://vimeo.com/123456",
    ],
)
def test_non_video_urls_yield_none(text: str) -> None:
    assert extract_video_id(text) is None


def test_id_with_hyphen_and_underscore_is_accepted() -> None:
    # Both are legal in YouTube ids and a naive alphanumeric check would reject them.
    assert extract_video_id("https://youtu.be/a-b_c1234XY") == "a-b_c1234XY"


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/playlist?list=PLabcdef",
        "https://music.youtube.com/playlist?list=OLAK5uy_abc",
        "https://www.youtube.com/@somechannel",
        "https://www.youtube.com/channel/UCabcdef",
    ],
)
def test_playlist_urls_are_recognised(url: str) -> None:
    assert is_playlist(url) is True


def test_a_song_inside_a_queue_is_not_a_playlist() -> None:
    """Clicking a song in a radio queue must add one row, not two hundred.

    This is the case that would otherwise flood the library, so it is worth naming
    explicitly rather than leaving to the general parametrised sweep.
    """
    url = f"https://music.youtube.com/watch?v={VIDEO_ID}&list=RDAMVM{VIDEO_ID}"
    assert is_playlist(url) is False
    assert extract_video_id(url) == VIDEO_ID


def test_bare_id_is_not_a_playlist() -> None:
    assert is_playlist(VIDEO_ID) is False


def test_line_cleaning_drops_blanks_and_comments() -> None:
    lines = ["# my list", "", "   ", f"  https://youtu.be/{VIDEO_ID}  ", "#trailing note"]
    assert clean_url_lines(lines) == [f"https://youtu.be/{VIDEO_ID}"]


def test_a_paste_of_only_comments_yields_nothing() -> None:
    """The API distinguishes "no URLs supplied" from "added 0 songs" using this.

    Both the request model and Library.add_urls call it, so the two can never disagree
    about whether a payload contained anything.
    """
    assert clean_url_lines(["# just a note", "", "#another"]) == []


def test_a_url_containing_a_hash_is_not_treated_as_a_comment() -> None:
    # Only a leading # comments a line out; a fragment inside a URL must survive.
    assert clean_url_lines([f"https://youtu.be/{VIDEO_ID}#t=30"]) == [
        f"https://youtu.be/{VIDEO_ID}#t=30"
    ]
