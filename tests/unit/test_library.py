"""The library service: dedup, status transitions, healing, retries.

This is the file that matters. Everything asserted here runs against fakes, so it covers
the actual decision-making without a network call, an ffmpeg invocation or a real second
of waiting.
"""

from __future__ import annotations

import fcntl
from pathlib import Path

import pytest

from tests.conftest import FakeClock, RecordingSleep, meta
from tests.fakes import FakeDownloader, FakeTagger
from ymdl.library import Library
from ymdl.models import Status, Track
from ymdl.ports import DownloadResult

ID_A = "aaaaaaaaaaa"
ID_B = "bbbbbbbbbbb"


# --------------------------------------------------------------------------- adding


def test_adding_a_url_creates_a_pending_row(library: Library, downloader: FakeDownloader) -> None:
    url = f"https://www.youtube.com/watch?v={ID_A}"
    downloader.probe_results[url] = [meta(ID_A, title="Song", artist="Artist")]

    report = library.add_urls([url])

    assert len(report.added) == 1
    track = library.get(ID_A)
    assert track is not None
    assert track.status == Status.PENDING
    assert (track.artist, track.title) == ("Artist", "Song")


def test_re_adding_a_known_song_costs_no_network_call(
    library: Library, downloader: FakeDownloader
) -> None:
    """Deduplication happens before probing, on the locally-parsed id.

    That is what makes pasting a list you already added instant instead of a hundred
    round trips.
    """
    url = f"https://www.youtube.com/watch?v={ID_A}"
    downloader.probe_results[url] = [meta(ID_A)]
    library.add_urls([url])
    assert len(downloader.probe_calls) == 1

    report = library.add_urls([url])

    assert report.added == []
    assert report.duplicates == [ID_A]
    assert len(downloader.probe_calls) == 1  # unchanged


def test_different_url_shapes_for_one_song_dedup(
    library: Library, downloader: FakeDownloader
) -> None:
    watch = f"https://www.youtube.com/watch?v={ID_A}"
    downloader.probe_results[watch] = [meta(ID_A)]
    library.add_urls([watch])

    report = library.add_urls(
        [
            f"https://youtu.be/{ID_A}",
            f"https://music.youtube.com/watch?v={ID_A}&list=RDAMVM{ID_A}",
            ID_A,
        ]
    )

    assert report.added == []
    assert len(library.all_tracks()) == 1


def test_duplicates_within_one_paste_are_collapsed(
    library: Library, downloader: FakeDownloader
) -> None:
    url = f"https://www.youtube.com/watch?v={ID_A}"
    downloader.probe_results[url] = [meta(ID_A)]

    report = library.add_urls([url, f"https://youtu.be/{ID_A}"])

    assert len(report.added) == 1


def test_blank_lines_and_comments_are_ignored(library: Library, downloader: FakeDownloader) -> None:
    url = f"https://www.youtube.com/watch?v={ID_A}"
    downloader.probe_results[url] = [meta(ID_A)]

    report = library.add_urls(["", "   ", "# a comment", url])

    assert len(report.added) == 1
    assert report.failed == []


def test_a_playlist_url_expands_to_many_rows(library: Library, downloader: FakeDownloader) -> None:
    url = "https://www.youtube.com/playlist?list=PLabc"
    downloader.probe_results[url] = [meta(ID_A, title="One"), meta(ID_B, title="Two")]

    report = library.add_urls([url])

    assert len(report.added) == 2
    assert {t.title for t in library.all_tracks()} == {"One", "Two"}


def test_one_bad_url_does_not_abort_the_batch(library: Library, downloader: FakeDownloader) -> None:
    """A private or deleted video in the middle of a paste must not lose the rest."""
    good = f"https://www.youtube.com/watch?v={ID_B}"
    downloader.probe_results[good] = [meta(ID_B)]

    report = library.add_urls(["https://www.youtube.com/watch?v=zzzzzzzzzzz", good])

    assert len(report.added) == 1
    assert len(report.failed) == 1


def test_added_at_uses_the_injected_clock(library: Library, clock: FakeClock) -> None:
    library.add_meta([meta(ID_A)])
    track = library.get(ID_A)
    assert track is not None
    assert track.added_at.replace(tzinfo=None) < clock.current.replace(tzinfo=None)


# ------------------------------------------------------------------- needs_download


def test_pending_rows_need_downloading(library: Library) -> None:
    library.add_meta([meta(ID_A)])
    assert [t.video_id for t in library.pending()] == [ID_A]


def test_a_completed_row_is_left_alone(library: Library) -> None:
    library.add_meta([meta(ID_A)])
    library.sync()
    assert library.pending() == []


def test_a_failed_row_is_retried_on_the_next_sync(
    library: Library, downloader: FakeDownloader
) -> None:
    downloader.fail_video_ids[ID_A] = -1  # always fails
    library.add_meta([meta(ID_A)])
    library.sync()

    track = library.get(ID_A)
    assert track is not None
    assert track.status == Status.FAILED
    assert [t.video_id for t in library.pending()] == [ID_A]


def test_a_row_stuck_in_downloading_is_recovered(library: Library, session: object) -> None:
    """A sync killed mid-download leaves this state behind.

    Treating it as permanently in-progress would strand the song with no error and no
    way to notice, so it must be picked up again.
    """
    library.add_meta([meta(ID_A)])
    track = library.get(ID_A)
    assert track is not None
    track.status = Status.DOWNLOADING
    library.session.add(track)
    library.session.commit()

    assert [t.video_id for t in library.pending()] == [ID_A]


def test_deleting_a_file_makes_the_row_pending_again(library: Library, music_dir: Path) -> None:
    """Self-healing. Delete a song from disk, sync, and it comes back."""
    library.add_meta([meta(ID_A)])
    library.sync()
    track = library.get(ID_A)
    assert track is not None
    assert track.filepath is not None
    (music_dir / track.filepath).unlink()

    assert [t.video_id for t in library.pending()] == [ID_A]

    library.sync()
    assert (music_dir / track.filepath).exists()


def test_a_done_row_with_no_filepath_counts_as_missing(library: Library) -> None:
    library.add_meta([meta(ID_A)])
    track = library.get(ID_A)
    assert track is not None
    track.status = Status.DONE
    track.filepath = None
    library.session.add(track)
    library.session.commit()

    assert library.file_missing(track) is True
    assert [t.video_id for t in library.pending()] == [ID_A]


# --------------------------------------------------------------------------- syncing


def test_sync_records_what_was_actually_downloaded(
    library: Library, downloader: FakeDownloader, music_dir: Path
) -> None:
    downloader.codec = "opus"
    downloader.bitrate_kbps = 152
    library.add_meta([meta(ID_A, artist="Artist", title="Song")])

    report = library.sync()

    assert len(report.downloaded) == 1
    track = library.get(ID_A)
    assert track is not None
    assert track.status == Status.DONE
    assert track.codec == "opus"
    assert track.bitrate_kbps == 152
    assert track.filesize is not None and track.filesize > 0
    assert track.downloaded_at is not None
    assert (music_dir / "Artist - Song.opus").exists()


def test_filepath_is_stored_relative_to_the_music_directory(
    library: Library, music_dir: Path
) -> None:
    """Relative paths mean the library survives moving the music folder."""
    library.add_meta([meta(ID_A, artist="Artist", title="Song")])
    library.sync()

    track = library.get(ID_A)
    assert track is not None
    assert track.filepath == "Artist - Song.opus"
    assert not Path(track.filepath).is_absolute()


def test_sync_only_touches_rows_that_need_it(library: Library, downloader: FakeDownloader) -> None:
    library.add_meta([meta(ID_A), meta(ID_B)])
    library.sync()
    assert len(downloader.download_calls) == 2

    library.sync()

    assert len(downloader.download_calls) == 2  # nothing re-fetched


def test_limit_caps_the_batch(library: Library, downloader: FakeDownloader) -> None:
    library.add_meta([meta(ID_A), meta(ID_B)])

    report = library.sync(limit=1)

    assert len(report.downloaded) == 1
    assert len(downloader.download_calls) == 1
    assert len(library.pending()) == 1


def test_dry_run_downloads_nothing(library: Library, downloader: FakeDownloader) -> None:
    library.add_meta([meta(ID_A)])

    report = library.sync(dry_run=True)

    assert report.downloaded == []
    assert downloader.download_calls == []
    assert library.get(ID_A).status == Status.PENDING  # type: ignore[union-attr]


def test_two_songs_with_the_same_name_both_survive(
    library: Library, downloader: FakeDownloader, music_dir: Path
) -> None:
    """A remaster and an original share Artist - Title. Neither may overwrite the other."""
    library.add_meta(
        [
            meta(ID_A, artist="Artist", title="Song"),
            meta(ID_B, artist="Artist", title="Song"),
        ]
    )

    library.sync()

    assert (music_dir / "Artist - Song.opus").exists()
    assert (music_dir / "Artist - Song (2).opus").exists()
    paths = {t.filepath for t in library.all_tracks()}
    assert paths == {"Artist - Song.opus", "Artist - Song (2).opus"}


def test_a_failure_is_recorded_against_the_row(
    library: Library, downloader: FakeDownloader
) -> None:
    downloader.fail_video_ids[ID_A] = -1
    library.add_meta([meta(ID_A)])

    report = library.sync()

    assert len(report.failed) == 1
    track = library.get(ID_A)
    assert track is not None
    assert track.status == Status.FAILED
    assert track.last_error is not None and "fake failure" in track.last_error


def test_one_failure_does_not_stop_the_rest_of_the_batch(
    library: Library, downloader: FakeDownloader
) -> None:
    downloader.fail_video_ids[ID_A] = -1
    library.add_meta([meta(ID_A), meta(ID_B)])

    report = library.sync()

    assert [t.video_id for t in report.downloaded] == [ID_B]
    assert [t.video_id for t in report.failed] == [ID_A]


def test_a_transient_failure_is_retried_and_succeeds(
    library: Library, downloader: FakeDownloader, sleeper: RecordingSleep
) -> None:
    downloader.fail_video_ids[ID_A] = 1  # fails once, then works
    library.add_meta([meta(ID_A)])

    report = library.sync()

    assert len(report.downloaded) == 1
    assert len(downloader.download_calls) == 2
    assert sleeper.delays == [2.0]  # one backoff, at the base delay
    track = library.get(ID_A)
    assert track is not None
    assert track.status == Status.DONE
    assert track.last_error is None  # cleared on success


def test_retries_stop_at_the_policy_limit(
    library: Library, downloader: FakeDownloader, sleeper: RecordingSleep
) -> None:
    downloader.fail_video_ids[ID_A] = -1
    library.add_meta([meta(ID_A)])

    library.sync()

    assert len(downloader.download_calls) == 3  # max_attempts
    assert sleeper.delays == [2.0, 4.0]  # exponential, one fewer than attempts


# --------------------------------------------------------------------------- tagging


def test_your_tags_are_written_after_the_download(
    library: Library, tagger: FakeTagger, music_dir: Path
) -> None:
    """The tagger runs last, so your corrections beat whatever YouTube supplied."""
    library.add_meta([meta(ID_A, title="Song", artist="Artist", album="Album")])

    library.sync()

    assert len(tagger.writes) == 1
    write = tagger.writes[0]
    assert (write.title, write.artist, write.album) == ("Song", "Artist", "Album")
    assert write.path.name == "Artist - Song.opus"


def test_retag_updates_the_row_and_the_file(library: Library, tagger: FakeTagger) -> None:
    library.add_meta([meta(ID_A, title="Bad Title", artist="Bad Artist")])
    library.sync()
    tagger.writes.clear()

    track = library.retag(ID_A, title="Good Title", artist="Good Artist")

    assert (track.title, track.artist) == ("Good Title", "Good Artist")
    assert len(tagger.writes) == 1
    assert tagger.writes[0].title == "Good Title"


def test_retag_before_download_touches_no_file(library: Library, tagger: FakeTagger) -> None:
    library.add_meta([meta(ID_A)])

    library.retag(ID_A, title="New")

    assert tagger.writes == []
    assert library.get(ID_A).title == "New"  # type: ignore[union-attr]


def test_reset_requeues_a_failed_row(library: Library, downloader: FakeDownloader) -> None:
    downloader.fail_video_ids[ID_A] = -1
    library.add_meta([meta(ID_A)])
    library.sync()

    track = library.reset(ID_A)

    assert track.status == Status.PENDING
    assert track.attempts == 0
    assert track.last_error is None


# -------------------------------------------------------------- delete and stats


def test_delete_removes_the_row_but_keeps_the_file_by_default(
    library: Library, music_dir: Path
) -> None:
    """The safe default. Re-adding a URL is cheap; re-downloading audio is not, and a
    row removed by accident should not take the file with it."""
    library.add_meta([meta(ID_A, artist="Artist", title="Song")])
    library.sync()
    path = music_dir / "Artist - Song.opus"
    assert path.exists()

    library.delete(ID_A)

    assert library.get(ID_A) is None
    assert path.exists()


def test_delete_removes_the_file_when_asked(library: Library, music_dir: Path) -> None:
    library.add_meta([meta(ID_A, artist="Artist", title="Song")])
    library.sync()
    path = music_dir / "Artist - Song.opus"

    library.delete(ID_A, delete_file=True)

    assert library.get(ID_A) is None
    assert not path.exists()


def test_delete_survives_a_file_that_is_already_gone(library: Library, music_dir: Path) -> None:
    """Deleting a row whose file was removed by hand must still delete the row."""
    library.add_meta([meta(ID_A, artist="Artist", title="Song")])
    library.sync()
    (music_dir / "Artist - Song.opus").unlink()

    library.delete(ID_A, delete_file=True)

    assert library.get(ID_A) is None


def test_delete_of_an_unknown_id_raises(library: Library) -> None:
    with pytest.raises(KeyError):
        library.delete("zzzzzzzzzzz")


def test_a_deleted_song_can_be_added_again(library: Library, downloader: FakeDownloader) -> None:
    url = f"https://www.youtube.com/watch?v={ID_A}"
    downloader.probe_results[url] = [meta(ID_A)]
    library.add_urls([url])
    library.delete(ID_A)

    report = library.add_urls([url])

    assert len(report.added) == 1


def test_stats_counts_each_state(library: Library, downloader: FakeDownloader) -> None:
    downloader.fail_video_ids[ID_B] = -1
    library.add_meta([meta(ID_A), meta(ID_B), meta("ccccccccccc")])
    library.sync(limit=2)

    stats = library.stats()

    assert stats.total == 3
    assert stats.done == 1
    assert stats.failed == 1
    # The failed row and the never-attempted one both still need downloading.
    assert stats.pending == 2
    assert stats.bytes_on_disk > 0


def test_stats_of_an_empty_library_is_all_zeroes(library: Library) -> None:
    stats = library.stats()
    assert (stats.total, stats.done, stats.pending, stats.failed, stats.bytes_on_disk) == (
        0,
        0,
        0,
        0,
        0,
    )


def test_a_library_with_no_tagger_still_downloads(
    session: object, downloader: FakeDownloader, music_dir: Path, clock: FakeClock
) -> None:
    """The tagger is optional, so a missing one must not break the core path."""
    library = Library(
        session,  # type: ignore[arg-type]
        downloader=downloader,
        music_dir=music_dir,
        now=clock,
    )
    library.add_meta([meta(ID_A)])

    report = library.sync()

    assert len(report.downloaded) == 1


def test_status_values_round_trip_through_sqlite(library: Library) -> None:
    """The status column is a plain string holding StrEnum values.

    Worth pinning: a SQLAlchemy Enum column would store the member *name* instead, and
    every comparison against Status would quietly stop matching.
    """
    library.add_meta([meta(ID_A)])
    track = library.get(ID_A)
    assert track is not None
    assert track.status == "pending"
    assert track.status == Status.PENDING
    assert isinstance(track, Track)


# -------------------------------------------------------------------------- staging
# The music directory is synced to a phone as it changes (ADR 0008), so only finished,
# tagged files may ever appear in it.


def _staging_leftovers(music_dir: Path) -> list[Path]:
    return [
        p
        for p in (music_dir.parent / ".music-staging").rglob("*")
        if p.is_file() and p.name != ".lock"
    ]


def test_a_file_is_tagged_before_it_enters_the_music_directory(
    library: Library, tagger: FakeTagger, music_dir: Path
) -> None:
    library.add_meta([meta(ID_A)])

    library.sync()

    assert music_dir not in tagger.writes[0].path.parents
    assert [p.name for p in music_dir.iterdir()] == ["Test Artist - Test Track.opus"]
    assert _staging_leftovers(music_dir) == []


def test_a_failed_tag_write_leaves_nothing_in_the_music_directory(
    library: Library, tagger: FakeTagger, music_dir: Path
) -> None:
    tagger.fail = True
    library.add_meta([meta(ID_A)])

    report = library.sync()

    assert [t.video_id for t in report.failed] == [ID_A]
    assert list(music_dir.iterdir()) == []
    assert _staging_leftovers(music_dir) == []


# ----------------------------------------------------------------- background use


def test_a_background_pass_leaves_failed_rows_for_a_person(
    library: Library, downloader: FakeDownloader
) -> None:
    """Otherwise a dead video would be retried every half minute, forever."""
    downloader.fail_video_ids[ID_A] = -1
    library.add_meta([meta(ID_A)])
    library.sync()
    attempts = len(downloader.download_calls)

    library.sync(include_failed=False)

    assert len(downloader.download_calls) == attempts


def test_only_one_sync_can_run_at_a_time(library: Library, downloader: FakeDownloader) -> None:
    """The web server's worker and ``ymdl sync`` must not fetch the same row together."""
    real_download = downloader.download
    held: list[bool] = []

    def download(video_id: str, dest_dir: Path, basename: str) -> DownloadResult:
        with (library.staging_dir / ".lock").open("w") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                held.append(False)
            except BlockingIOError:
                held.append(True)
        return real_download(video_id, dest_dir, basename)

    downloader.download = download  # type: ignore[method-assign]
    library.add_meta([meta(ID_A)])

    library.sync()

    assert held == [True]
