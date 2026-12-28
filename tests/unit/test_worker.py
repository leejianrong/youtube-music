"""The background worker: when it runs, not what a run does."""

from __future__ import annotations

import threading

from ymdl.worker import SyncWorker


def test_it_runs_at_start_again_on_wake_and_survives_a_crash() -> None:
    ran = threading.Semaphore(0)
    calls: list[int] = []

    def run() -> None:
        calls.append(1)
        ran.release()
        if len(calls) == 1:
            raise RuntimeError("boom")

    worker = SyncWorker(run, interval=60)
    worker.start()
    try:
        assert ran.acquire(timeout=2)
        worker.wake()
        assert ran.acquire(timeout=2)
    finally:
        worker.stop()
