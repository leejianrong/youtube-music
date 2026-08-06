"""Wire shapes for the HTTP API.

Kept separate from the ``Track`` table on purpose. The table is storage and will change
for storage reasons; these are a contract the frontend depends on. Letting a SQLModel
table double as a response model means every column rename becomes a breaking API change,
and every column added becomes an accidental disclosure.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from ymdl.library import LibraryStats
from ymdl.models import Status, Track
from ymdl.ports import TrackMeta
from ymdl.urls import clean_url_lines

MAX_ADD_URLS = 500


class TrackOut(BaseModel):
    video_id: str
    title: str
    artist: str
    album: str | None
    duration_s: int | None
    status: Status
    filepath: str | None
    filesize: int | None
    codec: str | None
    bitrate_kbps: int | None
    attempts: int
    last_error: str | None
    added_at: datetime
    downloaded_at: datetime | None

    # Not a column: whether the file is actually on disk right now. The table needs it to
    # show which "done" rows the next sync will quietly re-fetch.
    file_present: bool

    @classmethod
    def from_track(cls, track: Track, *, file_present: bool) -> TrackOut:
        return cls(
            video_id=track.video_id,
            title=track.title,
            artist=track.artist,
            album=track.album,
            duration_s=track.duration_s,
            status=Status(track.status),
            filepath=track.filepath,
            filesize=track.filesize,
            codec=track.codec,
            bitrate_kbps=track.bitrate_kbps,
            attempts=track.attempts,
            last_error=track.last_error,
            added_at=track.added_at,
            downloaded_at=track.downloaded_at,
            file_present=file_present,
        )


class AddRequest(BaseModel):
    """URLs to add, as a list or as pasted text.

    Both shapes exist because both input paths are real: the frontend's paste box sends
    ``text`` verbatim, and a file import sends its lines. Splitting text here rather than
    in the browser keeps the "one URL per line, # is a comment" rule in one place.
    """

    urls: list[str] = Field(default_factory=list)
    text: str | None = None

    def all_urls(self) -> list[str]:
        collected = list(self.urls)
        if self.text:
            collected.extend(self.text.splitlines())
        return clean_url_lines(collected)

    @field_validator("urls")
    @classmethod
    def _cap_length(cls, value: list[str]) -> list[str]:
        # A paste of thousands of URLs would tie the server up probing for many minutes
        # with no way to see progress. Fail fast and let the user split it.
        if len(value) > MAX_ADD_URLS:
            raise ValueError(f"too many URLs at once (max {MAX_ADD_URLS})")
        return value


class FailedAdd(BaseModel):
    url: str
    error: str


class AddResponse(BaseModel):
    added: list[TrackOut]
    duplicates: list[str]
    failed: list[FailedAdd]


class TrackUpdate(BaseModel):
    """A tag correction. Every field optional; omitted fields are left alone."""

    title: str | None = None
    artist: str | None = None
    album: str | None = None

    def is_empty(self) -> bool:
        return self.title is None and self.artist is None and self.album is None


class SearchResult(BaseModel):
    video_id: str
    title: str
    artist: str
    album: str | None
    duration_s: int | None

    @classmethod
    def from_meta(cls, meta: TrackMeta) -> SearchResult:
        return cls(
            video_id=meta.video_id,
            title=meta.title,
            artist=meta.artist,
            album=meta.album,
            duration_s=meta.duration_s,
        )

    def to_meta(self) -> TrackMeta:
        return TrackMeta(
            video_id=self.video_id,
            title=self.title,
            artist=self.artist,
            album=self.album,
            duration_s=self.duration_s,
        )


class StatsOut(BaseModel):
    total: int
    done: int
    pending: int
    failed: int
    bytes_on_disk: int

    @classmethod
    def from_stats(cls, stats: LibraryStats) -> StatsOut:
        return cls(
            total=stats.total,
            done=stats.done,
            pending=stats.pending,
            failed=stats.failed,
            bytes_on_disk=stats.bytes_on_disk,
        )


class HealthOut(BaseModel):
    status: str
    version: str
    music_dir: str
    tracks: int
