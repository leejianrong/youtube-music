"""The library schema.

One table. The primary key is the YouTube video id rather than the URL, because the
same song reaches you through several URL shapes (``youtu.be/ID``,
``music.youtube.com/watch?v=ID&list=...``, ``youtube.com/watch?v=ID&t=42``) and all of
them must collapse to one row.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlmodel import Field, SQLModel


class Status(StrEnum):
    PENDING = "pending"
    DOWNLOADING = "downloading"
    DONE = "done"
    FAILED = "failed"


class Track(SQLModel, table=True):
    """A song you want on disk, and what happened when we tried to put it there.

    ``status`` is a plain ``str`` column rather than a SQLAlchemy ``Enum``: ``StrEnum``
    members *are* strings, so assignment and comparison against :class:`Status` both
    work, and the database stores the readable lowercase value instead of the member
    name. It also means adding a status later needs no migration.
    """

    __tablename__ = "track"

    video_id: str = Field(primary_key=True, max_length=16)

    # What we will write into the file's tags. Seeded from YouTube, then corrected by
    # you — YouTube titles are not tags.
    title: str
    artist: str
    album: str | None = None
    duration_s: int | None = None

    status: str = Field(default=Status.PENDING, index=True)

    # Relative to the music directory, so moving the library does not invalidate rows.
    filepath: str | None = None
    filesize: int | None = None

    # What we actually got, as opposed to what we asked for. Worth recording: it is the
    # only way to notice after the fact that a download silently fell back to a worse
    # stream.
    codec: str | None = None
    bitrate_kbps: int | None = None

    attempts: int = 0
    last_error: str | None = None

    added_at: datetime
    downloaded_at: datetime | None = None
