"""Writing your tags over YouTube's.

This runs *after* yt-dlp's ``FFmpegMetadata`` postprocessor, deliberately. yt-dlp writes
whatever the uploader put in the video title; this writes what you put in the table, and
last write wins.

Opus lives in an Ogg container and uses Vorbis comments, so the tag keys are the
plain uppercase names — no ID3 frames involved.
"""

from __future__ import annotations

from pathlib import Path

import structlog

log = structlog.get_logger(__name__)


class TaggingError(RuntimeError):
    """The file could not be tagged."""


class MutagenTagger:
    """Implements :class:`ymdl.ports.Tagger` for Opus and the fallback containers."""

    def write_tags(
        self,
        path: Path,
        *,
        title: str,
        artist: str,
        album: str | None = None,
    ) -> None:
        import mutagen
        from mutagen.easyid3 import EasyID3
        from mutagen.id3 import ID3NoHeaderError
        from mutagen.mp3 import MP3
        from mutagen.mp4 import MP4

        if not path.exists():
            raise TaggingError(f"{path} does not exist")

        try:
            if path.suffix.lower() == ".mp3":
                try:
                    audio = EasyID3(path)
                except ID3NoHeaderError:
                    mp3 = MP3(path)
                    mp3.add_tags()
                    mp3.save()
                    audio = EasyID3(path)
                _write_simple(audio, title, artist, album)
            elif path.suffix.lower() in {".m4a", ".mp4", ".aac"}:
                mp4 = MP4(path)
                mp4["\xa9nam"] = [title]
                mp4["\xa9ART"] = [artist]
                if album:
                    mp4["\xa9alb"] = [album]
                mp4.save()
            else:
                # Opus, Ogg Vorbis, FLAC — all Vorbis comments.
                audio = mutagen.File(path)
                if audio is None:
                    raise TaggingError(f"mutagen could not identify {path.name}")
                _write_simple(audio, title, artist, album)
        except TaggingError:
            raise
        except Exception as exc:
            raise TaggingError(f"{type(exc).__name__}: {exc}") from exc

        log.debug("tags_written", path=str(path), title=title, artist=artist)


def _write_simple(audio: object, title: str, artist: str, album: str | None) -> None:
    """Set Vorbis-comment style keys and save."""
    audio["title"] = [title]  # type: ignore[index]
    audio["artist"] = [artist]  # type: ignore[index]
    if album:
        audio["album"] = [album]  # type: ignore[index]
    audio.save()  # type: ignore[attr-defined]
