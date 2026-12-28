"""Environment checks.

Only the checks that need no external binary are covered here. ``run_checks`` shells out
to ffmpeg, which makes it exactly the kind of thing the fast layer must not touch — so
these target the individual check functions instead. Whether ffmpeg is genuinely present
on a given machine is what ``make doctor`` answers, and it is not a property of this code.
"""

from __future__ import annotations

from pathlib import Path

from ymdl.doctor import (
    Check,
    Level,
    check_free_space,
    check_service,
    check_tailnet,
    check_update,
    check_writable,
    worst_level,
)


def test_worst_level_prefers_failures() -> None:
    checks = [
        Check("a", Level.OK, ""),
        Check("b", Level.WARN, ""),
        Check("c", Level.FAIL, ""),
    ]
    assert worst_level(checks) is Level.FAIL


def test_worst_level_reports_warnings_when_nothing_failed() -> None:
    assert worst_level([Check("a", Level.OK, ""), Check("b", Level.WARN, "")]) is Level.WARN


def test_worst_level_of_all_clear_is_ok() -> None:
    assert worst_level([Check("a", Level.OK, "")]) is Level.OK


def test_worst_level_of_nothing_is_ok() -> None:
    assert worst_level([]) is Level.OK


def test_a_missing_directory_is_created_rather_than_reported_broken(tmp_path: Path) -> None:
    """First run has no music/ or data/ yet; that is normal, not a failure."""
    music = tmp_path / "music"

    check = check_writable("music directory", music)

    assert check.level is Level.OK
    assert music.exists()


def test_a_nested_missing_path_is_created(tmp_path: Path) -> None:
    check = check_writable("library directory", tmp_path / "a" / "b" / "c")
    assert check.level is Level.OK


def test_an_unwritable_directory_fails(tmp_path: Path) -> None:
    locked = tmp_path / "locked"
    locked.mkdir(mode=0o500)
    try:
        check = check_writable("music directory", locked / "music")
        assert check.level is Level.FAIL
        assert check.fix is not None
    finally:
        # Restore permissions so pytest's tmp_path cleanup can remove it.
        locked.chmod(0o700)


def test_the_write_probe_leaves_nothing_behind(tmp_path: Path) -> None:
    music = tmp_path / "music"
    check_writable("music directory", music)
    assert list(music.iterdir()) == []


def test_free_space_reports_a_real_measurement(tmp_path: Path) -> None:
    check = check_free_space(tmp_path)
    assert check.level in (Level.OK, Level.WARN)
    assert "GB free" in check.detail


def test_free_space_measures_the_parent_when_the_directory_is_absent(tmp_path: Path) -> None:
    """Called before the music directory exists on a first run."""
    check = check_free_space(tmp_path / "not-created-yet")
    assert "GB free" in check.detail


# ------------------------------------------------------------------ the service


def test_a_running_service_is_ok_and_a_stopped_one_names_the_fix() -> None:
    assert check_service("active").level is Level.OK
    stopped = check_service("failed")
    assert stopped.level is Level.FAIL
    assert stopped.fix is not None


def test_the_tailnet_check_needs_the_page_to_be_published() -> None:
    assert check_tailnet("https://box.ts.net\n|-- / proxy http://127.0.0.1:8080").level is Level.OK
    missing = check_tailnet("No serve config")
    assert missing.level is Level.FAIL
    assert missing.fix == "tailscale serve --bg 8080"


def test_a_failed_update_is_reported(tmp_path: Path) -> None:
    status = tmp_path / "status"
    assert check_update(status).level is Level.OK  # not run yet
    status.write_text("failed: yt-dlp 9 did not pass\n")
    failed = check_update(status)
    assert failed.level is Level.WARN
    assert "did not pass" in failed.detail
    assert failed.fix is not None
