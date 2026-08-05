"""Where things live, and how to build a wired-up Library.

The composition root. This is the only place that knows both the Protocols and their real
implementations; everywhere else depends on one side or the other, never both.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import structlog

from ymdl.adapters import MutagenTagger, YtDlpDownloader, YtMusicSearch
from ymdl.db import create_db_engine, session_scope
from ymdl.library import Library


@dataclass(frozen=True, slots=True)
class Settings:
    music_dir: Path
    db_path: Path
    cookies_from_browser: str | None = None

    @classmethod
    def from_env(cls) -> Settings:
        root = Path(os.environ.get("YMDL_ROOT", ".")).expanduser()
        return cls(
            music_dir=Path(os.environ.get("YMDL_MUSIC_DIR", root / "music")).expanduser(),
            db_path=Path(os.environ.get("YMDL_DB", root / "data" / "library.db")).expanduser(),
            cookies_from_browser=os.environ.get("YMDL_COOKIES_FROM_BROWSER") or None,
        )


def configure_logging(*, verbose: bool = False) -> None:
    """Structured logs, rendered for a human at the console.

    Key-value output rather than prose, so that when something fails the video id is a
    field you can grep rather than a fragment of a sentence.
    """
    logging.basicConfig(
        format="%(message)s",
        level=logging.DEBUG if verbose else logging.INFO,
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="%H:%M:%S"),
            structlog.dev.ConsoleRenderer(colors=True),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.DEBUG if verbose else logging.INFO
        ),
        cache_logger_on_first_use=True,
    )


@contextmanager
def open_library(settings: Settings) -> Iterator[Library]:
    """Open the library with real adapters attached."""
    engine = create_db_engine(settings.db_path)
    with session_scope(engine) as session:
        yield Library(
            session,
            downloader=YtDlpDownloader(cookies_from_browser=settings.cookies_from_browser),
            search=YtMusicSearch(),
            tagger=MutagenTagger(),
            music_dir=settings.music_dir,
        )
