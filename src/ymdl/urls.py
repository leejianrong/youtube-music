"""Extracting the canonical video id from the many URL shapes YouTube hands out.

Doing this locally rather than asking yt-dlp means the deduplication check costs nothing
and works offline: pasting a URL you already have is answered instantly instead of after
a network round trip.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from urllib.parse import parse_qs, urlparse

VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")

_PATH_PREFIXES = ("/embed/", "/shorts/", "/live/", "/v/")


def extract_video_id(text: str) -> str | None:
    """Return the 11-character video id in ``text``, or ``None`` if there isn't one.

    Accepts a bare id, a watch URL, ``youtu.be`` short link, ``music.youtube.com``,
    embeds, shorts and live URLs. Extra query parameters (playlist position, timestamp,
    tracking tags) are discarded.
    """
    text = text.strip()
    if not text:
        return None

    if VIDEO_ID.match(text):
        return text

    if "://" not in text:
        # Bare host forms like "youtu.be/xxxxxxxxxxx" would otherwise parse as a path.
        text = f"https://{text}"

    try:
        parsed = urlparse(text)
    except ValueError:
        return None

    host = (parsed.hostname or "").lower().removeprefix("www.")

    if host in {"youtu.be", "y2u.be"}:
        candidate = parsed.path.lstrip("/").split("/", 1)[0]
        return candidate if VIDEO_ID.match(candidate) else None

    if not (host.endswith("youtube.com") or host.endswith("youtube-nocookie.com")):
        return None

    if values := parse_qs(parsed.query).get("v"):
        candidate = values[0]
        return candidate if VIDEO_ID.match(candidate) else None

    for prefix in _PATH_PREFIXES:
        if parsed.path.startswith(prefix):
            candidate = parsed.path[len(prefix) :].split("/", 1)[0]
            return candidate if VIDEO_ID.match(candidate) else None

    return None


def clean_url_lines(lines: Iterable[str]) -> list[str]:
    """Reduce pasted text or a file's lines to the URLs it actually contains.

    Blank lines vanish and ``#`` starts a comment, so a saved list can be annotated.

    Shared by the CLI, the API's request model and ``Library.add_urls`` deliberately: the
    API has to know whether a payload contains any URLs *before* calling the library, and
    if it answered that with its own copy of the rule the two would drift. A paste of
    nothing but comments would then report "added 0 songs" instead of "no URLs supplied".
    """
    cleaned = []
    for raw in lines:
        line = raw.strip()
        if line and not line.startswith("#"):
            cleaned.append(line)
    return cleaned


def is_playlist(text: str) -> bool:
    """True if the URL points at a playlist rather than (or as well as) one video.

    A ``watch?v=...&list=...`` URL is deliberately *not* treated as a playlist: you
    clicked a song that happened to sit in a queue, and expanding it into 200 rows is
    never what you meant.
    """
    if "://" not in text:
        text = f"https://{text}"
    try:
        parsed = urlparse(text)
    except ValueError:
        return False

    host = (parsed.hostname or "").lower().removeprefix("www.")
    if not host.endswith("youtube.com"):
        return False

    if parsed.path.rstrip("/") == "/playlist":
        return "list" in parse_qs(parsed.query)

    if parsed.path.startswith(("/channel/", "/@")):
        return True

    # A "list" parameter with no video of its own is a bare playlist reference.
    return "list" in parse_qs(parsed.query) and extract_video_id(text) is None
