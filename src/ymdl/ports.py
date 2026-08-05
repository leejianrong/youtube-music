"""The seams.

Three boundaries separate this program from the outside world: YouTube's video servers,
YouTube Music's search, and the tag bytes inside an audio file. Each gets a Protocol
here, a real adapter in :mod:`ymdl.adapters`, and a fake in ``tests/fakes``.

Everything interesting — deduplication, status transitions, retry decisions, filename
collisions, noticing a file has vanished from disk — lives behind these three
Protocols in :mod:`ymdl.library`, and is therefore testable with no network, no ffmpeg
and no sleeping.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

Clock = Callable[[], datetime]
"""Injected so rows get deterministic timestamps under test."""


@dataclass(frozen=True, slots=True)
class TrackMeta:
    """What we know about a song before downloading it."""

    video_id: str
    title: str
    artist: str
    album: str | None = None
    duration_s: int | None = None


@dataclass(frozen=True, slots=True)
class DownloadResult:
    """What we ended up with on disk."""

    filepath: Path
    filesize: int
    codec: str
    bitrate_kbps: int | None = None


class DownloadError(RuntimeError):
    """A download failed in a way worth recording against the row and retrying."""


class ProbeError(RuntimeError):
    """A URL could not be resolved to any track metadata."""


class Downloader(Protocol):
    def probe(self, url: str) -> list[TrackMeta]:
        """Resolve a URL to metadata without downloading audio.

        Returns a list because one URL can be many songs: a playlist, an album, a
        channel. A single video yields a one-element list.

        Raises:
            ProbeError: the URL yielded nothing usable.
        """
        ...

    def download(self, video_id: str, dest_dir: Path, basename: str) -> DownloadResult:
        """Fetch the best audio stream and remux it into ``dest_dir/basename.opus``.

        ``basename`` carries no extension: the adapter owns the container choice, since
        it is the only part of the system that knows which stream it got.

        Raises:
            DownloadError: anything went wrong.
        """
        ...


class MusicSearch(Protocol):
    def search(self, query: str, limit: int = 5) -> list[TrackMeta]:
        """Find candidate songs for a free-text query, best match first."""
        ...


class Tagger(Protocol):
    def write_tags(
        self,
        path: Path,
        *,
        title: str,
        artist: str,
        album: str | None = None,
    ) -> None:
        """Overwrite the file's tags with these values.

        Called last, after the downloader has embedded whatever YouTube supplied, so
        that your corrections win over the uploader's formatting.
        """
        ...
