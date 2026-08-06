"""Environment checks.

Only the checks that need no external binary are covered here. ``run_checks`` shells out
to ffmpeg, which makes it exactly the kind of thing the fast layer must not touch — so
these target the individual check functions instead. Whether ffmpeg is genuinely present
on a given machine is what ``make doctor`` answers, and it is not a property of this code.
"""

from __future__ import annotations

from pathlib import Path

from ymdl.doctor import Check, Level, check_free_space, check_writable, worst_level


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
