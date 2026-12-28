"""The yt-dlp updater, run against stand-ins for ``uv`` and ``systemctl``."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "deploy" / "update-ytdlp.sh"

# The "installed version" is whatever the last sync copied out of uv.lock.
FAKE_UV = """#!/usr/bin/env bash
case "$*" in
    lock*) echo new > uv.lock ;;
    sync*) cp uv.lock installed ;;
    *pytest*) exit "${TESTS_EXIT}" ;;
    *) cat installed ;;
esac
"""
FAKE_SYSTEMCTL = """#!/usr/bin/env bash
echo "$*" >> restarts
"""


def run_update(tmp_path: Path, *, tests_exit: int) -> subprocess.CompletedProcess[str]:
    app = tmp_path / "app"
    (app / "deploy").mkdir(parents=True)
    shutil.copy(SCRIPT, app / "deploy")
    (app / "uv.lock").write_text("old\n")
    (app / "installed").write_text("old\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("uv", FAKE_UV), ("systemctl", FAKE_SYSTEMCTL)):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)

    env = {
        "PATH": f"{bin_dir}:/usr/bin:/bin",
        "YMDL_ROOT": str(tmp_path / "root"),
        "TESTS_EXIT": str(tests_exit),
    }
    return subprocess.run(
        [str(app / "deploy" / SCRIPT.name)], env=env, capture_output=True, text=True, check=False
    )


@pytest.mark.parametrize(
    ("tests_exit", "installed", "restarted", "status"),
    [(0, "new", True, "ok: new"), (1, "old", False, "failed: yt-dlp new did not pass")],
)
def test_a_new_version_is_kept_only_if_downloads_still_work(
    tmp_path: Path, tests_exit: int, installed: str, restarted: bool, status: str
) -> None:
    result = run_update(tmp_path, tests_exit=tests_exit)

    assert result.returncode == tests_exit
    assert (tmp_path / "app" / "installed").read_text().strip() == installed
    assert (tmp_path / "app" / "uv.lock").read_text().strip() == installed
    assert (tmp_path / "app" / "restarts").exists() is restarted
    assert (tmp_path / "root" / "data" / "ytdlp-update.status").read_text().startswith(status)
