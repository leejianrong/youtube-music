"""A Tagger that records what it was asked to write."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True, slots=True)
class TagWrite:
    path: Path
    title: str
    artist: str
    album: str | None


@dataclass
class FakeTagger:
    """Implements :class:`ymdl.ports.Tagger`."""

    writes: list[TagWrite] = field(default_factory=list)
    fail: bool = False

    def write_tags(
        self,
        path: Path,
        *,
        title: str,
        artist: str,
        album: str | None = None,
    ) -> None:
        if self.fail:
            raise RuntimeError("fake tagger failure")
        self.writes.append(TagWrite(path=path, title=title, artist=artist, album=album))
