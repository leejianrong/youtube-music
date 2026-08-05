"""YouTube Music search.

Why ``ytmusicapi`` and not ``yt-dlp``'s ``ytsearch5:``: a YouTube Music search returns
``artists``, ``album``, ``title`` and ``duration`` as separate structured fields, because
that is what the music service's own catalogue holds. A plain YouTube search returns one
promotional video title that has to be guessed apart.

Since correct tags are the point of the whole exercise, taking metadata from the service
that already has it right removes most of the manual editing. See ADR 0002.
"""

from __future__ import annotations

from functools import cached_property
from typing import Any

import structlog

from ymdl.ports import TrackMeta

log = structlog.get_logger(__name__)

UNKNOWN_ARTIST = "Unknown Artist"


class YtMusicSearch:
    """Implements :class:`ymdl.ports.MusicSearch`. Needs no authentication."""

    @cached_property
    def _client(self) -> Any:
        # Constructed lazily: importing and initialising ytmusicapi costs a moment, and
        # the CLI paths that never search should not pay for it.
        from ytmusicapi import YTMusic

        return YTMusic()

    def search(self, query: str, limit: int = 5) -> list[TrackMeta]:
        try:
            results = self._client.search(query, filter="songs", limit=limit)
        except Exception as exc:
            log.warning("search_failed", query=query, error=str(exc))
            return []

        metas: list[TrackMeta] = []
        for item in results[:limit]:
            meta = _meta_from_result(item)
            if meta is not None:
                metas.append(meta)
        return metas


def _meta_from_result(item: dict[str, Any]) -> TrackMeta | None:
    video_id = item.get("videoId")
    title = item.get("title")
    if not video_id or not title:
        # Podcast episodes and unavailable tracks come back without a playable id.
        return None

    artists = item.get("artists") or []
    names = [str(a.get("name")).strip() for a in artists if isinstance(a, dict) and a.get("name")]
    artist = ", ".join(names) if names else UNKNOWN_ARTIST

    album_obj = item.get("album")
    album = None
    if isinstance(album_obj, dict) and album_obj.get("name"):
        album = str(album_obj["name"]).strip()

    return TrackMeta(
        video_id=str(video_id),
        title=str(title).strip(),
        artist=artist,
        album=album,
        duration_s=_duration_seconds(item),
    )


def _duration_seconds(item: dict[str, Any]) -> int | None:
    """Read the duration, preferring the numeric field over the ``m:ss`` string."""
    if (seconds := item.get("duration_seconds")) is not None:
        try:
            return int(seconds)
        except (TypeError, ValueError):
            pass

    text = item.get("duration")
    if not isinstance(text, str) or ":" not in text:
        return None

    total = 0
    try:
        for part in text.split(":"):
            total = total * 60 + int(part)
    except ValueError:
        return None
    return total
