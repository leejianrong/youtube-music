"""Environment checks.

Almost every failure in a tool like this is environmental rather than logical: ffmpeg
built without libopus, a yt-dlp that has gone stale against a YouTube change, a full
disk, a read-only output directory. Each of those produces a confusing error somewhere
deep in a download; this turns them into one line that names the fix.

That is why ``make doctor`` exists rather than a health endpoint — an endpoint would tell
you the process is alive, which was never the thing in doubt.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

MIN_FREE_BYTES = 1_000_000_000  # 1 GB — roughly 300 songs at Opus bitrates.
CMD_TIMEOUT = 20


class Level(StrEnum):
    OK = "ok"
    WARN = "warn"
    FAIL = "fail"


@dataclass(frozen=True, slots=True)
class Check:
    name: str
    level: Level
    detail: str
    fix: str | None = None


def run_checks(*, music_dir: Path, db_path: Path) -> list[Check]:
    return [
        _check_binary("ffmpeg", "sudo apt install ffmpeg"),
        _check_binary("ffprobe", "sudo apt install ffmpeg"),
        _check_opus_support(),
        _check_yt_dlp(),
        _check_mutagen(),
        _check_writable("music directory", music_dir),
        _check_writable("library directory", db_path.parent),
        _check_free_space(music_dir),
    ]


def worst_level(checks: list[Check]) -> Level:
    if any(c.level is Level.FAIL for c in checks):
        return Level.FAIL
    if any(c.level is Level.WARN for c in checks):
        return Level.WARN
    return Level.OK


def _check_binary(name: str, fix: str) -> Check:
    path = shutil.which(name)
    if path is None:
        return Check(name, Level.FAIL, "not found on PATH", fix)

    version = "installed"
    try:
        proc = subprocess.run(
            [path, "-version"], capture_output=True, text=True, timeout=CMD_TIMEOUT, check=False
        )
        if proc.stdout:
            version = proc.stdout.splitlines()[0][:80]
    except (OSError, subprocess.SubprocessError):
        pass

    return Check(name, Level.OK, version)


def _check_opus_support() -> Check:
    """Verify ffmpeg can encode Opus.

    Not needed for the normal remux path, which copies the stream without touching an
    encoder — but it is needed for the fallback when a video has no Opus audio, and a
    missing encoder would only surface on whichever unlucky song hit that path.
    """
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        return Check("libopus encoder", Level.FAIL, "ffmpeg missing", "sudo apt install ffmpeg")

    try:
        proc = subprocess.run(
            [ffmpeg, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=CMD_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return Check("libopus encoder", Level.WARN, f"could not query ffmpeg: {exc}")

    if "libopus" in proc.stdout:
        return Check("libopus encoder", Level.OK, "available")
    if "opus" in proc.stdout:
        return Check("libopus encoder", Level.WARN, "only ffmpeg's native opus encoder found")
    return Check(
        "libopus encoder",
        Level.WARN,
        "no opus encoder; remuxing still works, transcode fallback will not",
        "install an ffmpeg build with libopus",
    )


def _check_yt_dlp() -> Check:
    try:
        from yt_dlp.version import __version__ as ytdlp_version
    except ImportError:
        return Check("yt-dlp", Level.FAIL, "not importable", "uv sync")

    # yt-dlp versions are date-stamped (2025.01.15). A stale one is the single most
    # common cause of sudden extraction failures, so it is worth flagging by age.
    detail = ytdlp_version
    parts = ytdlp_version.split(".")
    if len(parts) >= 3 and parts[0].isdigit():
        from datetime import UTC, datetime

        try:
            released = datetime(int(parts[0]), int(parts[1]), int(parts[2]), tzinfo=UTC)
        except ValueError:
            return Check("yt-dlp", Level.OK, detail)

        age_days = (datetime.now(UTC) - released).days
        if age_days > 90:
            return Check(
                "yt-dlp",
                Level.WARN,
                f"{detail} is {age_days} days old",
                "uv lock --upgrade-package yt-dlp && uv sync",
            )
        detail = f"{detail} ({age_days} days old)"

    return Check("yt-dlp", Level.OK, detail)


def _check_mutagen() -> Check:
    try:
        from mutagen import version_string
    except ImportError:
        return Check(
            "mutagen",
            Level.FAIL,
            "not importable; Opus cover art needs it",
            "uv sync",
        )
    return Check("mutagen", Level.OK, version_string)


def _check_writable(label: str, directory: Path) -> Check:
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / ".ymdl-write-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        return Check(label, Level.FAIL, f"{directory}: {exc.strerror or exc}", "check permissions")
    return Check(label, Level.OK, str(directory))


def _check_free_space(directory: Path) -> Check:
    target = directory if directory.exists() else directory.parent
    try:
        usage = shutil.disk_usage(target)
    except OSError as exc:
        return Check("free space", Level.WARN, f"could not measure: {exc}")

    gigabytes = usage.free / 1_000_000_000
    if usage.free < MIN_FREE_BYTES:
        return Check("free space", Level.WARN, f"{gigabytes:.1f} GB free", "free up disk")
    return Check("free space", Level.OK, f"{gigabytes:.1f} GB free")
