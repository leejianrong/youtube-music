"""Runs a sync in the background, so adding a song is all the web page has to do.

Only the scheduling lives here. What a sync does is :class:`~ymdl.library.Library`'s business.
"""

from __future__ import annotations

import threading
from collections.abc import Callable

import structlog

log = structlog.get_logger(__name__)


class SyncWorker:
    def __init__(self, run: Callable[[], object], *, interval: float = 30.0) -> None:
        self._run = run
        # Also wakes on its own, to pick up rows added from the CLI.
        self._interval = interval
        self._wake = threading.Event()
        self._stopped = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="ymdl-sync", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def wake(self) -> None:
        self._wake.set()

    def stop(self) -> None:
        self._stopped.set()
        self._wake.set()
        # A download in flight is abandoned; the next start picks its row up again.
        self._thread.join(timeout=5)

    def _loop(self) -> None:
        while not self._stopped.is_set():
            # Cleared before the run, so a song added during it triggers another pass.
            self._wake.clear()
            try:
                self._run()
            except Exception:
                log.exception("background_sync_failed")
            self._wake.wait(self._interval)
