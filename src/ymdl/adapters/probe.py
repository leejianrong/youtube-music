"""Asking ffprobe what we actually ended up with.

Recording the real codec and bitrate is how a silent quality regression becomes visible.
If a yt-dlp change or a format-selector edit ever starts producing 128 kbps AAC instead
of Opus, the table shows it on the very next download rather than never.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

FFPROBE_TIMEOUT = 30


@dataclass(frozen=True, slots=True)
class AudioInfo:
    codec: str
    bitrate_kbps: int | None
    duration_s: float | None


def ffprobe_audio(path: Path) -> AudioInfo:
    """Read the first audio stream's codec, bitrate and duration.

    Falls back to deriving bitrate from filesize and duration, because Opus in an Ogg
    container frequently reports no per-stream ``bit_rate`` at all.
    """
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        raise RuntimeError("ffprobe not found on PATH; run `make doctor`")

    proc = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=codec_name,bit_rate:format=bit_rate,duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=FFPROBE_TIMEOUT,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path.name}: {proc.stderr.strip()}")

    payload = json.loads(proc.stdout or "{}")
    streams = payload.get("streams") or [{}]
    fmt = payload.get("format") or {}

    codec = str(streams[0].get("codec_name") or "unknown")
    duration = _as_float(fmt.get("duration"))
    bitrate = _as_int(streams[0].get("bit_rate")) or _as_int(fmt.get("bit_rate"))

    kbps: int | None = None
    if bitrate:
        kbps = round(bitrate / 1000)
    elif duration and duration > 0:
        kbps = round((path.stat().st_size * 8) / duration / 1000)

    return AudioInfo(codec=codec, bitrate_kbps=kbps, duration_s=duration)


def compressed_payload_md5(path: Path) -> str:
    """Hash the *compressed* audio packets, ignoring container and tags.

    This is the precise test for a remux: copying a stream into a new container leaves
    every compressed byte untouched, so the hash is unchanged. Re-encoding always changes
    it.

    Preferred over :func:`decoded_audio_md5` for that question. Opus stores its leading
    padding differently in WebM (``CodecDelay``) and Ogg (``pre-skip``), so a genuine
    copy can decode to a slightly different number of leading samples — which would make
    a PCM comparison report a transcode that never happened.
    """
    ffmpeg = _require("ffmpeg")
    proc = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(path), "-map", "a:0", "-c:a", "copy", "-f", "data", "-"],
        capture_output=True,
        timeout=FFPROBE_TIMEOUT * 4,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"ffmpeg copy failed for {path.name}: {proc.stderr.decode(errors='replace').strip()}"
        )

    return hashlib.md5(proc.stdout, usedforsecurity=False).hexdigest()


def audio_payload_bytes(path: Path) -> int:
    """Total size of the compressed audio packets, in bytes."""
    ffprobe = _require("ffprobe")
    proc = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "packet=size",
            "-of",
            "csv=p=0",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=FFPROBE_TIMEOUT * 4,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe packets failed for {path.name}: {proc.stderr.strip()}")

    return sum(int(line) for line in proc.stdout.split() if line.strip().isdigit())


def _require(binary: str) -> str:
    path = shutil.which(binary)
    if path is None:
        raise RuntimeError(f"{binary} not found on PATH; run `make doctor`")
    return path


def _as_int(value: object) -> int | None:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def _as_float(value: object) -> float | None:
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return None
