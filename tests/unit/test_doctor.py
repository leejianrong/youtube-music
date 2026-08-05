"""Environment checks.

Only the pure logic is covered here — level aggregation and writability, which need no
external binaries. Whether ffmpeg is genuinely present is what ``make doctor`` answers on
a real machine; asserting it in the fast layer would make the gate depend on the host.
"""

from __future__ import annotations

from pathlib import Path

from ymdl.doctor import Check, Level, run_checks, worst_level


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
    db = tmp_path / "data" / "library.db"

    checks = {c.name: c for c in run_checks(music_dir=music, db_path=db)}

    assert checks["music directory"].level is Level.OK
    assert checks["library directory"].level is Level.OK
    assert music.exists()
    assert db.parent.exists()


def test_an_unwritable_directory_fails(tmp_path: Path) -> None:
    locked = tmp_path / "locked"
    locked.mkdir(mode=0o500)
    try:
        checks = {
            c.name: c for c in run_checks(music_dir=locked / "music", db_path=tmp_path / "x.db")
        }
        assert checks["music directory"].level is Level.FAIL
        assert checks["music directory"].fix is not None
    finally:
        # Restore permissions so pytest's tmp_path cleanup can remove it.
        locked.chmod(0o700)


def test_the_write_probe_leaves_nothing_behind(tmp_path: Path) -> None:
    music = tmp_path / "music"
    run_checks(music_dir=music, db_path=tmp_path / "data" / "library.db")
    assert list(music.iterdir()) == []
