"""Retry policy, as pure arithmetic.

Deliberately not a decorator and deliberately not calling ``sleep``: the policy computes
a delay and the caller waits. That keeps the interesting part — how long, how many times,
which errors are worth retrying — assertable in microseconds instead of forcing a test to
actually wait four seconds to check that it waits four seconds.
"""

from __future__ import annotations

from dataclasses import dataclass

MAX_ATTEMPTS = 3


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    max_attempts: int = MAX_ATTEMPTS
    base_seconds: float = 2.0
    cap_seconds: float = 60.0

    def should_retry(self, attempts: int) -> bool:
        """Given the number of attempts already made, is another one warranted?"""
        return attempts < self.max_attempts

    def delay_for(self, attempts: int) -> float:
        """Seconds to wait before attempt number ``attempts + 1``.

        Exponential from ``base_seconds``, capped. YouTube's rate limiting responds well
        to backing off and badly to hammering, and the cap keeps a long sync from
        stalling for a quarter of an hour on one bad row.
        """
        if attempts <= 0:
            return 0.0
        return float(min(self.cap_seconds, self.base_seconds * 2.0 ** (attempts - 1)))
