"""A MusicSearch that returns whatever it was handed."""

from __future__ import annotations

from dataclasses import dataclass, field

from ymdl.ports import TrackMeta


@dataclass
class FakeSearch:
    """Implements :class:`ymdl.ports.MusicSearch`."""

    results: list[TrackMeta] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)

    def search(self, query: str, limit: int = 5) -> list[TrackMeta]:
        self.queries.append(query)
        return self.results[:limit]
