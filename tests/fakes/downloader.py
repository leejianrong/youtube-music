"""A Downloader that writes small placeholder files instead of fetching audio."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ymdl.naming import unique_path
from ymdl.ports import DownloadError, DownloadResult, ProbeError, TrackMeta

# Enough bytes that filesize assertions are meaningful without any real audio.
PLACEHOLDER = b"OpusHead" + b"\x00" * 512


@dataclass
class FakeDownloader:
    """Implements :class:`ymdl.ports.Downloader`.

    Configure it by populating ``probe_results`` and ``fail_video_ids``. It records every
    call so tests can assert on retry behaviour without inspecting internals.
    """

    probe_results: dict[str, list[TrackMeta]] = field(default_factory=dict)

    # video_id -> how many times to fail before succeeding. A value of -1 always fails.
    fail_video_ids: dict[str, int] = field(default_factory=dict)

    codec: str = "opus"
    bitrate_kbps: int | None = 152

    probe_calls: list[str] = field(default_factory=list)
    download_calls: list[tuple[str, str]] = field(default_factory=list)

    def probe(self, url: str) -> list[TrackMeta]:
        self.probe_calls.append(url)
        if url in self.probe_results:
            return self.probe_results[url]
        raise ProbeError(f"fake has no result for {url!r}")

    def download(self, video_id: str, dest_dir: Path, basename: str) -> DownloadResult:
        self.download_calls.append((video_id, basename))

        remaining = self.fail_video_ids.get(video_id, 0)
        if remaining != 0:
            if remaining > 0:
                self.fail_video_ids[video_id] = remaining - 1
            raise DownloadError(f"fake failure for {video_id}")

        dest_dir.mkdir(parents=True, exist_ok=True)
        path = unique_path(dest_dir, basename, ".opus")
        path.write_bytes(PLACEHOLDER)
        return DownloadResult(
            filepath=path,
            filesize=path.stat().st_size,
            codec=self.codec,
            bitrate_kbps=self.bitrate_kbps,
        )
