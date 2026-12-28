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
# Present once `make deploy` has run; a development checkout has nothing to check.
SERVICE_UNIT = Path.home() / ".config/systemd/user/ymdl.service"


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
    checks = [
        check_binary("ffmpeg", "sudo apt install ffmpeg"),
        check_binary("ffprobe", "sudo apt install ffmpeg"),
        check_opus_support(),
        check_yt_dlp(),
        check_mutagen(),
        check_writable("music directory", music_dir),
        check_writable("library directory", db_path.parent),
        check_free_space(music_dir),
    ]
    if SERVICE_UNIT.exists():
        checks += [
            check_service(_output("systemctl", "--user", "is-active", "ymdl")),
            check_tailnet(_output("tailscale", "serve", "status")),
            check_update(db_path.parent / "ytdlp-update.status"),
        ]
    return checks


def check_service(state: str) -> Check:
    if state.strip() == "active":
        return Check("service", Level.OK, "running")
    return Check(
        "service",
        Level.FAIL,
        state.strip() or "unknown",
        "systemctl --user restart ymdl; journalctl --user -u ymdl",
    )


def check_tailnet(serve_status: str) -> Check:
    if "127.0.0.1:8080" in serve_status:
        return Check("tailnet", Level.OK, serve_status.split()[0])
    return Check("tailnet", Level.FAIL, "the page is not published", "tailscale serve --bg 8080")


def check_update(status_file: Path) -> Check:
    if not status_file.exists():
        return Check("yt-dlp update", Level.OK, "not run yet")
    result = status_file.read_text(encoding="utf-8").strip()
    if result.startswith("ok"):
        return Check("yt-dlp update", Level.OK, result)
    return Check("yt-dlp update", Level.WARN, result, "journalctl --user -u ymdl-update")


def _output(*command: str) -> str:
    try:
        proc = subprocess.run(
            command, capture_output=True, text=True, timeout=CMD_TIMEOUT, check=False
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return str(exc)
    return proc.stdout.strip() or proc.stderr.strip()


def worst_level(checks: list[Check]) -> Level:
    if any(c.level is Level.FAIL for c in checks):
        return Level.FAIL
    if any(c.level is Level.WARN for c in checks):
        return Level.WARN
    return Level.OK


def check_binary(name: str, fix: str) -> Check:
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


def check_opus_support() -> Check:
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


def check_yt_dlp() -> Check:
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


def check_mutagen() -> Check:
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


def check_writable(label: str, directory: Path) -> Check:
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / ".ymdl-write-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        return Check(label, Level.FAIL, f"{directory}: {exc.strerror or exc}", "check permissions")
    return Check(label, Level.OK, str(directory))


def check_free_space(directory: Path) -> Check:
    target = directory if directory.exists() else directory.parent
    try:
        usage = shutil.disk_usage(target)
    except OSError as exc:
        return Check("free space", Level.WARN, f"could not measure: {exc}")

    gigabytes = usage.free / 1_000_000_000
    if usage.free < MIN_FREE_BYTES:
        return Check("free space", Level.WARN, f"{gigabytes:.1f} GB free", "free up disk")
    return Check("free space", Level.OK, f"{gigabytes:.1f} GB free")
