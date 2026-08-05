"""The yt-dlp adapter — where the quality decision actually lives.

The format selector and the postprocessor chain here are the whole reason this project
sounds good. Read :doc:`ADR 0001 <../../docs/adr/0001-opus-remux-never-transcode>` before
changing either.

The short version: YouTube's best audio stream is Opus at roughly 130-160 kbps VBR.
``FFmpegExtractAudio`` with ``preferredcodec="opus"`` copies that stream into an Opus
container when the source is already Opus, which is a remux — no decode, no re-encode,
no generational loss. Asking for any other ``preferredcodec`` forces a transcode and
throws away quality for nothing.
"""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import Any

import structlog

from ymdl.adapters.probe import ffprobe_audio
from ymdl.metadata import meta_from_info
from ymdl.naming import unique_path
from ymdl.ports import DownloadError, DownloadResult, ProbeError, TrackMeta

log = structlog.get_logger(__name__)

TARGET_SUFFIX = ".opus"

# Prefer a native Opus stream so the postprocessor can copy it. The later alternatives
# are genuine fallbacks for the rare video with no Opus audio at all; they will be
# transcoded, and the recorded codec/bitrate on the row will show that it happened.
FORMAT_SELECTOR = "bestaudio[acodec=opus]/bestaudio[ext=webm]/bestaudio/best"

# An Opus file below this is not a copy of YouTube's best stream (itag 251 sits at about
# 130 kbps). The usual cause is that no Opus format was offered at all, the selector fell
# through to a progressive AAC stream, and the postprocessor transcoded it — which is how
# a broken extractor turns into silent quality loss rather than an error.
SUSPICIOUSLY_LOW_KBPS = 100


def base_options() -> dict[str, Any]:
    """yt-dlp options shared by probing and downloading.

    Public because the integration suite must download its reference stream with exactly
    these options. Selecting a stream under different options and then comparing the two
    compares different audio, which is a test that can only mislead.

    Deliberately does **not** override ``player_client``. Pinning it to specific clients
    caused yt-dlp to return no Opus formats whatsoever, so the selector fell through to a
    progressive AAC stream that then got transcoded to Opus — a real, silent quality loss.
    yt-dlp's own client defaults are maintained against YouTube's changes; this project is
    not in a position to second-guess them.
    """
    return {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        # Errors are raised as exceptions and mapped onto the row; printing them as well
        # would interleave with the Rich progress display.
        "ignoreerrors": False,
        "socket_timeout": 30,
    }


class YtDlpDownloader:
    """Implements :class:`ymdl.ports.Downloader`."""

    def __init__(
        self,
        *,
        cookies_from_browser: str | None = None,
        embed_thumbnail: bool = True,
        sleep_interval: float = 1.0,
        max_sleep_interval: float = 4.0,
    ) -> None:
        self.cookies_from_browser = cookies_from_browser
        self.embed_thumbnail = embed_thumbnail
        # A small randomised pause between requests. Cheap insurance against being
        # treated as a scraper on a long sync.
        self.sleep_interval = sleep_interval
        self.max_sleep_interval = max_sleep_interval

    # ------------------------------------------------------------------- probing

    def probe(self, url: str) -> list[TrackMeta]:
        from yt_dlp import YoutubeDL
        from yt_dlp.utils import DownloadError as YtDlpDownloadError

        from ymdl.urls import is_playlist

        playlist = is_playlist(url)
        opts = self._base_opts()
        opts["skip_download"] = True
        if playlist:
            # Flat extraction costs one request for the whole playlist instead of one
            # per entry. It yields ids, titles and durations but no artist/album fields,
            # so playlist rows land with rougher tags than single videos and get tidied
            # in the table.
            opts["extract_flat"] = "in_playlist"
        else:
            opts["noplaylist"] = True

        try:
            with YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
        except YtDlpDownloadError as exc:
            raise ProbeError(_terse(str(exc))) from exc
        except Exception as exc:
            raise ProbeError(f"{type(exc).__name__}: {_terse(str(exc))}") from exc

        if not info:
            raise ProbeError("no metadata returned")

        entries = info.get("entries")
        if entries is None:
            return [self._meta_from(info)]

        metas: list[TrackMeta] = []
        for entry in entries:
            if not entry:
                # Private, deleted or region-blocked entries come through as None.
                continue
            with contextlib.suppress(ProbeError):
                metas.append(self._meta_from(entry))

        if not metas:
            raise ProbeError("playlist contained no playable entries")
        return metas

    def _meta_from(self, info: dict[str, Any]) -> TrackMeta:
        video_id = info.get("id")
        if not video_id:
            raise ProbeError("entry had no video id")

        title, artist, album = meta_from_info(info)
        duration = info.get("duration")
        return TrackMeta(
            video_id=str(video_id),
            title=title,
            artist=artist,
            album=album,
            duration_s=int(duration) if duration else None,
        )

    # ---------------------------------------------------------------- downloading

    def download(self, video_id: str, dest_dir: Path, basename: str) -> DownloadResult:
        dest_dir.mkdir(parents=True, exist_ok=True)

        # Resolve collisions before downloading rather than after, so the output template
        # is already unique and yt-dlp never overwrites an existing song.
        target = unique_path(dest_dir, basename, TARGET_SUFFIX)
        stem = target.stem

        try:
            self._run_download(video_id, dest_dir, stem, embed_thumbnail=self.embed_thumbnail)
        except _ThumbnailFailure as exc:
            # Cover art is cosmetic; losing the song over it is not a trade worth making.
            log.warning("thumbnail_embed_failed", video_id=video_id, error=str(exc))
            self._run_download(video_id, dest_dir, stem, embed_thumbnail=False)

        produced = self._locate_output(dest_dir, stem)
        info = ffprobe_audio(produced)

        if info.codec != "opus":
            # Not fatal — some videos genuinely have no Opus stream — but worth saying
            # out loud, because the usual cause is a broken format selector.
            log.warning(
                "unexpected_codec",
                video_id=video_id,
                codec=info.codec,
                expected="opus",
            )
        elif info.bitrate_kbps is not None and info.bitrate_kbps < SUSPICIOUSLY_LOW_KBPS:
            # Opus, but too small to be a copy of YouTube's best stream. This is the
            # shape a transcode leaves behind, and it is invisible otherwise: the file
            # plays fine and the codec column reads "opus".
            log.warning(
                "suspiciously_low_bitrate",
                video_id=video_id,
                bitrate_kbps=info.bitrate_kbps,
                hint="source may have been transcoded rather than remuxed",
            )

        return DownloadResult(
            filepath=produced,
            filesize=produced.stat().st_size,
            codec=info.codec,
            bitrate_kbps=info.bitrate_kbps,
        )

    def _run_download(
        self,
        video_id: str,
        dest_dir: Path,
        stem: str,
        *,
        embed_thumbnail: bool,
    ) -> None:
        from yt_dlp import YoutubeDL
        from yt_dlp.utils import DownloadError as YtDlpDownloadError
        from yt_dlp.utils import PostProcessingError

        opts = self._base_opts()
        opts.update(
            {
                "format": FORMAT_SELECTOR,
                "outtmpl": str(dest_dir / f"{stem}.%(ext)s"),
                "noplaylist": True,
                "writethumbnail": embed_thumbnail,
                "postprocessors": self._postprocessors(embed_thumbnail=embed_thumbnail),
                "retries": 3,
                "fragment_retries": 3,
                "sleep_interval": self.sleep_interval,
                "max_sleep_interval": self.max_sleep_interval,
            }
        )

        try:
            with YoutubeDL(opts) as ydl:
                code = ydl.download([f"https://www.youtube.com/watch?v={video_id}"])
        except PostProcessingError as exc:
            message = str(exc)
            if embed_thumbnail and "thumbnail" in message.lower():
                raise _ThumbnailFailure(_terse(message)) from exc
            raise DownloadError(_terse(message)) from exc
        except YtDlpDownloadError as exc:
            raise DownloadError(_terse(str(exc))) from exc
        except Exception as exc:
            raise DownloadError(f"{type(exc).__name__}: {_terse(str(exc))}") from exc

        if code != 0:
            raise DownloadError(f"yt-dlp exited with status {code}")

    def _postprocessors(self, *, embed_thumbnail: bool) -> list[dict[str, Any]]:
        """The chain, in the order it must run.

        ``FFmpegExtractAudio`` first (it is what produces the ``.opus`` file), then the
        thumbnail conversion, then tags, then the cover art. The conversion step is not
        optional for Opus: YouTube serves WebP thumbnails and Opus cover art has to be
        JPEG or PNG.
        """
        pps: list[dict[str, Any]] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "opus",
                # "0" means "best"; with a native Opus source the postprocessor copies
                # the stream and this value is never consulted.
                "preferredquality": "0",
                "nopostoverwrites": False,
            }
        ]
        if embed_thumbnail:
            pps.append({"key": "FFmpegThumbnailsConvertor", "format": "jpg"})
        pps.append({"key": "FFmpegMetadata", "add_metadata": True, "add_chapters": False})
        if embed_thumbnail:
            pps.append({"key": "EmbedThumbnail", "already_have_thumbnail": False})
        return pps

    def _locate_output(self, dest_dir: Path, stem: str) -> Path:
        expected = dest_dir / f"{stem}{TARGET_SUFFIX}"
        if expected.exists():
            return expected

        # A non-Opus fallback stream leaves a different extension behind.
        candidates = [
            p
            for p in dest_dir.glob(f"{glob_escape(stem)}.*")
            # Leftover artwork and part-files are not the audio.
            if p.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".part", ".ytdl"}
        ]
        if not candidates:
            raise DownloadError(f"download produced no file for {stem!r}")
        return max(candidates, key=lambda p: p.stat().st_size)

    def _base_opts(self) -> dict[str, Any]:
        opts = base_options()
        if self.cookies_from_browser:
            opts["cookiesfrombrowser"] = (self.cookies_from_browser, None, None, None)
        return opts


class _ThumbnailFailure(RuntimeError):
    """Internal: the download succeeded but cover art embedding did not."""


def glob_escape(text: str) -> str:
    """Escape glob metacharacters in a literal filename stem.

    Song titles contain brackets and question marks often enough that an unescaped
    ``glob`` would silently fail to find the file it just wrote.
    """
    return "".join(f"[{c}]" if c in "*?[]" else c for c in text)


def _terse(message: str) -> str:
    """Collapse a yt-dlp error to one line.

    yt-dlp errors carry ANSI colour, an ``ERROR:`` prefix and often a stack of causes.
    The row's ``last_error`` column is meant to be readable in a table cell.
    """
    first = message.strip().splitlines()[0] if message.strip() else "unknown error"
    for prefix in ("ERROR: ", "\x1b[0;31mERROR:\x1b[0m "):
        first = first.removeprefix(prefix)
    return first[:400]
