"""The retry policy.

Asserted as arithmetic, in microseconds. A test that verified "waits four seconds" by
actually waiting four seconds would make the fast gate slow enough to start getting
bypassed, and a bypassed gate protects nothing.
"""

from __future__ import annotations

from ymdl.retry import RetryPolicy


def test_no_delay_before_the_first_attempt() -> None:
    assert RetryPolicy().delay_for(0) == 0.0


def test_delay_doubles_each_attempt() -> None:
    policy = RetryPolicy(base_seconds=2.0, cap_seconds=60.0)
    assert policy.delay_for(1) == 2.0
    assert policy.delay_for(2) == 4.0
    assert policy.delay_for(3) == 8.0
    assert policy.delay_for(4) == 16.0


def test_delay_is_capped() -> None:
    """Without a cap, a long sync stalls for a quarter of an hour on one bad row."""
    policy = RetryPolicy(base_seconds=2.0, cap_seconds=10.0)
    assert policy.delay_for(10) == 10.0


def test_negative_attempts_are_treated_as_zero() -> None:
    assert RetryPolicy().delay_for(-5) == 0.0


def test_should_retry_stops_at_max_attempts() -> None:
    policy = RetryPolicy(max_attempts=3)
    assert policy.should_retry(0) is True
    assert policy.should_retry(2) is True
    assert policy.should_retry(3) is False
    assert policy.should_retry(99) is False
