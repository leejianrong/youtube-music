"""Shared fixtures.

Every fixture here is deterministic: no wall clock, no sleeping, no network, no ffmpeg.
A test that needs any of those belongs in ``tests/integration`` behind the ``network``
marker.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlmodel import Session

from tests.fakes import FakeDownloader, FakeSearch, FakeTagger
from ymdl.db import create_memory_engine
from ymdl.library import Library
from ymdl.ports import TrackMeta
from ymdl.retry import RetryPolicy

FIXED_NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


class FakeClock:
    """A clock that advances only when a test tells it to.

    Rows carry ``added_at`` and ``downloaded_at``; a real clock would make ordering
    assertions depend on how fast the test ran.
    """

    def __init__(self, start: datetime = FIXED_NOW, step: timedelta = timedelta(seconds=1)) -> None:
        self.current = start
        self.step = step

    def __call__(self) -> datetime:
        value = self.current
        self.current += self.step
        return value


class RecordingSleep:
    """Captures the delays a sync *would* have waited, without waiting them."""

    def __init__(self) -> None:
        self.delays: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)


@pytest.fixture(autouse=True)
def isolate_from_the_real_library(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Point every ``Settings.from_env()`` at throwaway paths, for every test.

    Structural rather than incidental. Any code path that falls back to the configured
    location — a forgotten dependency override, an app lifespan, a CLI helper — would
    otherwise read and write the developer's actual music library. That happened once:
    an API fixture ran the app's lifespan and created ``data/library.db`` in the working
    tree. Autouse means it cannot happen again regardless of which test is at fault.
    """
    root = tmp_path_factory.mktemp("ymdl-root")
    monkeypatch.setenv("YMDL_ROOT", str(root))
    monkeypatch.setenv("YMDL_MUSIC_DIR", str(root / "music"))
    monkeypatch.setenv("YMDL_DB", str(root / "data" / "library.db"))
    monkeypatch.delenv("YMDL_COOKIES_FROM_BROWSER", raising=False)


@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_memory_engine()
    with Session(engine) as sess:
        yield sess


@pytest.fixture
def music_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "music"
    directory.mkdir()
    return directory


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def sleeper() -> RecordingSleep:
    return RecordingSleep()


@pytest.fixture
def downloader() -> FakeDownloader:
    return FakeDownloader()


@pytest.fixture
def tagger() -> FakeTagger:
    return FakeTagger()


@pytest.fixture
def searcher() -> FakeSearch:
    return FakeSearch()


@pytest.fixture
def library(
    session: Session,
    downloader: FakeDownloader,
    tagger: FakeTagger,
    searcher: FakeSearch,
    music_dir: Path,
    clock: FakeClock,
    sleeper: RecordingSleep,
) -> Library:
    return Library(
        session,
        downloader=downloader,
        search=searcher,
        tagger=tagger,
        music_dir=music_dir,
        now=clock,
        retry=RetryPolicy(max_attempts=3, base_seconds=2.0, cap_seconds=60.0),
        sleep=sleeper,
    )


def meta(video_id: str = "aaaaaaaaaaa", **overrides: object) -> TrackMeta:
    """Build a TrackMeta with sensible placeholder values."""
    fields: dict[str, object] = {
        "video_id": video_id,
        "title": "Test Track",
        "artist": "Test Artist",
        "album": None,
        "duration_s": 210,
    }
    fields.update(overrides)
    return TrackMeta(**fields)  # type: ignore[arg-type]
