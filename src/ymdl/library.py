"""The library service: everything that decides *what* to do, none of the doing.

All external contact happens through the Protocols in :mod:`ymdl.ports`, so this module
runs identically against real YouTube and against in-memory fakes. That is where the
bugs would be, so that is what the fast test layer covers.
"""

from __future__ import annotations

import fcntl
import shutil
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path

import structlog
from sqlmodel import Session, col, select

from ymdl.models import Status, Track
from ymdl.naming import track_basename, unique_path
from ymdl.ports import (
    Clock,
    Downloader,
    DownloadError,
    DownloadResult,
    MusicSearch,
    ProbeError,
    Tagger,
    TrackMeta,
)
from ymdl.retry import RetryPolicy
from ymdl.urls import clean_url_lines, extract_video_id

log = structlog.get_logger(__name__)


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(slots=True)
class AddReport:
    added: list[Track] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)
    failed: list[tuple[str, str]] = field(default_factory=list)

    @property
    def summary(self) -> str:
        parts = [f"{len(self.added)} added"]
        if self.duplicates:
            parts.append(f"{len(self.duplicates)} already in library")
        if self.failed:
            parts.append(f"{len(self.failed)} could not be resolved")
        return ", ".join(parts)


@dataclass(frozen=True, slots=True)
class LibraryStats:
    total: int
    done: int
    pending: int
    failed: int
    bytes_on_disk: int


@dataclass(slots=True)
class SyncReport:
    downloaded: list[Track] = field(default_factory=list)
    failed: list[Track] = field(default_factory=list)
    skipped: int = 0

    @property
    def summary(self) -> str:
        parts = [f"{len(self.downloaded)} downloaded"]
        if self.failed:
            parts.append(f"{len(self.failed)} failed")
        if self.skipped:
            parts.append(f"{self.skipped} already present")
        return ", ".join(parts)


ProgressHook = Callable[[Track, str], None]
"""Called as ``(track, event)`` where event is one of start/done/failed/retry."""


class Library:
    def __init__(
        self,
        session: Session,
        *,
        downloader: Downloader,
        music_dir: Path,
        search: MusicSearch | None = None,
        tagger: Tagger | None = None,
        now: Clock = utcnow,
        retry: RetryPolicy | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.session = session
        self.downloader = downloader
        self.search_backend = search
        self.tagger = tagger
        self.music_dir = music_dir
        # A sibling, so the final move is a rename on one filesystem, and outside
        # ``music_dir``, which is synced to the phone as it changes (ADR 0008).
        self.staging_dir = music_dir.parent / f".{music_dir.name}-staging"
        self.now = now
        self.retry = retry or RetryPolicy()
        # Injected so tests assert on the delays that *would* be waited rather than
        # spending real seconds waiting them.
        self.sleep = sleep

    # ------------------------------------------------------------------ queries

    def get(self, video_id: str) -> Track | None:
        return self.session.get(Track, video_id)

    def all_tracks(self) -> Sequence[Track]:
        return self.session.exec(select(Track).order_by(col(Track.added_at))).all()

    def by_status(self, status: Status) -> Sequence[Track]:
        stmt = select(Track).where(Track.status == status).order_by(col(Track.added_at))
        return self.session.exec(stmt).all()

    def file_missing(self, track: Track) -> bool:
        """True if a row claims to be downloaded but its file is not on disk."""
        if track.filepath is None:
            return True
        return not (self.music_dir / track.filepath).exists()

    def needs_download(self, track: Track) -> bool:
        """Should ``sync`` attempt this row?

        ``DOWNLOADING`` counts as needing work: the only way a row is left in that state
        is a sync that died mid-flight, and treating it as in-progress forever would
        strand the song silently.
        """
        if track.status in (Status.PENDING, Status.FAILED, Status.DOWNLOADING):
            return True
        if track.status == Status.DONE:
            # Self-healing: delete a file and the next sync fetches it again.
            return self.file_missing(track)
        return False

    def pending(self) -> list[Track]:
        return [t for t in self.all_tracks() if self.needs_download(t)]

    def file_for(self, video_id: str) -> Path:
        """The audio file for a row. ``KeyError`` if there is no row or no file."""
        track = self.get(video_id)
        if track is None or track.filepath is None or self.file_missing(track):
            raise KeyError(video_id)
        return self.music_dir / track.filepath

    # ------------------------------------------------------------------ adding

    def search(self, query: str, limit: int = 5) -> list[TrackMeta]:
        if self.search_backend is None:
            raise RuntimeError("no search backend configured")
        return self.search_backend.search(query, limit=limit)

    def add_meta(self, metas: Iterable[TrackMeta]) -> AddReport:
        """Insert rows for already-resolved metadata."""
        report = AddReport()
        for meta in metas:
            if self.get(meta.video_id) is not None:
                report.duplicates.append(meta.video_id)
                continue
            track = Track(
                video_id=meta.video_id,
                title=meta.title,
                artist=meta.artist,
                album=meta.album,
                duration_s=meta.duration_s,
                status=Status.PENDING,
                added_at=self.now(),
            )
            self.session.add(track)
            report.added.append(track)

        self.session.commit()
        for track in report.added:
            self.session.refresh(track)
        return report

    def add_urls(self, urls: Iterable[str]) -> AddReport:
        """Resolve URLs (or bare video ids) to rows.

        Anything already in the library is skipped before probing, so re-pasting a list
        you already added costs no network calls at all.
        """
        report = AddReport()

        # Ids already accounted for by an *earlier* URL in this batch. A song must not
        # join this set before its own probe result is filtered against it, or the very
        # URL that resolved it would be discarded as its own duplicate.
        resolved: set[str] = set()

        for url in clean_url_lines(urls):
            video_id = extract_video_id(url)
            if video_id is not None:
                if video_id in resolved:
                    continue  # the same song, pasted twice in one batch
                if self.get(video_id) is not None:
                    resolved.add(video_id)
                    report.duplicates.append(video_id)
                    continue

            try:
                metas = self.downloader.probe(url)
            except ProbeError as exc:
                report.failed.append((url, str(exc)))
                continue
            except Exception as exc:  # an adapter raising something unmapped
                log.warning("probe_failed", url=url, error=str(exc))
                report.failed.append((url, f"{type(exc).__name__}: {exc}"))
                continue

            fresh = [m for m in metas if m.video_id not in resolved]
            resolved.update(m.video_id for m in fresh)
            sub = self.add_meta(fresh)
            report.added.extend(sub.added)
            report.duplicates.extend(sub.duplicates)

        return report

    def retag(
        self,
        video_id: str,
        *,
        title: str | None = None,
        artist: str | None = None,
        album: str | None = None,
    ) -> Track:
        """Correct a row's tags, and the file's too if it has been downloaded."""
        track = self.get(video_id)
        if track is None:
            raise KeyError(video_id)

        if title is not None:
            track.title = title
        if artist is not None:
            track.artist = artist
        if album is not None:
            track.album = album

        self.session.add(track)
        self.session.commit()
        self.session.refresh(track)

        if self.tagger is not None and track.filepath and not self.file_missing(track):
            self.tagger.write_tags(
                self.music_dir / track.filepath,
                title=track.title,
                artist=track.artist,
                album=track.album,
            )
        return track

    def reset(self, video_id: str) -> Track:
        """Mark a row for re-download, clearing its failure history."""
        track = self.get(video_id)
        if track is None:
            raise KeyError(video_id)
        track.status = Status.PENDING
        track.attempts = 0
        track.last_error = None
        self.session.add(track)
        self.session.commit()
        self.session.refresh(track)
        return track

    def delete(self, video_id: str, *, delete_file: bool = False) -> None:
        """Remove a row from the library.

        ``delete_file`` defaults to False, and that default is the safe one: removing a
        row is a bookkeeping change you might undo by re-adding the URL, whereas removing
        the audio is not recoverable without downloading it again. A caller that wants
        the file gone has to say so.
        """
        track = self.get(video_id)
        if track is None:
            raise KeyError(video_id)

        if delete_file and track.filepath:
            path = self.music_dir / track.filepath
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                # The row still goes; a file we cannot remove is worth reporting but not
                # worth blocking on.
                log.warning("file_delete_failed", video_id=video_id, path=str(path), error=str(exc))

        self.session.delete(track)
        self.session.commit()

    def stats(self) -> LibraryStats:
        """Counts and total size across the library."""
        tracks = list(self.all_tracks())
        return LibraryStats(
            total=len(tracks),
            done=sum(1 for t in tracks if t.status == Status.DONE),
            failed=sum(1 for t in tracks if t.status == Status.FAILED),
            pending=len(self.pending()),
            bytes_on_disk=sum(t.filesize or 0 for t in tracks if t.status == Status.DONE),
        )

    # ------------------------------------------------------------------ syncing

    def sync(
        self,
        *,
        limit: int | None = None,
        dry_run: bool = False,
        on_progress: ProgressHook | None = None,
        include_failed: bool = True,
    ) -> SyncReport:
        """Download every row that needs it.

        Sequential on purpose. Parallel downloads buy little on a home connection and
        cost a great deal in bot-detection risk, and a single ordered pass makes the
        progress output readable.
        """
        report = SyncReport()
        if dry_run:
            report.skipped = len(self.pending()[:limit])
            return report

        self.music_dir.mkdir(parents=True, exist_ok=True)
        with self._only_sync():
            # Read the queue only now: whoever held the lock may have emptied it.
            self.session.expire_all()
            queue = self.pending()
            if not include_failed:
                queue = [t for t in queue if t.status != Status.FAILED]
            for track in queue[:limit]:
                self._download_one(track, report, on_progress)

        return report

    @contextmanager
    def _only_sync(self) -> Iterator[None]:
        """One sync at a time across processes: the web server's worker and the CLI."""
        self.staging_dir.mkdir(parents=True, exist_ok=True)
        with (self.staging_dir / ".lock").open("w") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            yield

    def _download_one(
        self,
        track: Track,
        report: SyncReport,
        on_progress: ProgressHook | None,
    ) -> None:
        if on_progress:
            on_progress(track, "start")

        track.status = Status.DOWNLOADING
        self.session.add(track)
        self.session.commit()

        while True:
            basename = track_basename(track.artist, track.title)
            try:
                result = self._fetch(track, basename)
            except DownloadError as exc:
                self._record_failure(track, str(exc))
            except Exception as exc:
                self._record_failure(track, f"{type(exc).__name__}: {exc}")
            else:
                self._record_success(track, result)
                report.downloaded.append(track)
                if on_progress:
                    on_progress(track, "done")
                return

            if not self.retry.should_retry(track.attempts):
                report.failed.append(track)
                if on_progress:
                    on_progress(track, "failed")
                return

            delay = self.retry.delay_for(track.attempts)
            log.info(
                "retrying",
                video_id=track.video_id,
                attempt=track.attempts + 1,
                delay_s=delay,
            )
            if on_progress:
                on_progress(track, "retry")
            self.sleep(delay)

    def _fetch(self, track: Track, basename: str) -> DownloadResult:
        """Download and tag out of sight, then move the finished file into the library."""
        workdir = self.staging_dir / track.video_id
        shutil.rmtree(workdir, ignore_errors=True)  # leftovers from a killed run
        try:
            result = self.downloader.download(track.video_id, workdir, basename)
            if self.tagger is not None:
                self.tagger.write_tags(
                    result.filepath,
                    title=track.title,
                    artist=track.artist,
                    album=track.album,
                )
            target = unique_path(self.music_dir, basename, result.filepath.suffix)
            result.filepath.replace(target)
            return replace(result, filepath=target, filesize=target.stat().st_size)
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    def _record_success(self, track: Track, result: DownloadResult) -> None:
        track.status = Status.DONE
        track.filepath = str(result.filepath.relative_to(self.music_dir))
        track.filesize = result.filesize
        track.codec = result.codec
        track.bitrate_kbps = result.bitrate_kbps
        track.downloaded_at = self.now()
        track.last_error = None
        self.session.add(track)
        self.session.commit()

    def _record_failure(self, track: Track, error: str) -> None:
        track.attempts += 1
        track.last_error = error
        track.status = Status.FAILED
        self.session.add(track)
        self.session.commit()
        log.warning("download_failed", video_id=track.video_id, error=error)


__all__ = ["AddReport", "Library", "LibraryStats", "SyncReport", "unique_path", "utcnow"]
