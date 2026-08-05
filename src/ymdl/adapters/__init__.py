"""Real implementations of the :mod:`ymdl.ports` Protocols.

This package is the only part of the codebase that imports ``yt_dlp``, ``ytmusicapi``,
``mutagen`` or invokes ``ffmpeg``. Keeping that contained is what lets the rest of the
system be tested without any of them.
"""

from ymdl.adapters.tags import MutagenTagger
from ymdl.adapters.ytdl import YtDlpDownloader
from ymdl.adapters.ytmusic import YtMusicSearch

__all__ = ["MutagenTagger", "YtDlpDownloader", "YtMusicSearch"]
