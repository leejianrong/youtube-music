"""In-memory stand-ins for the three :mod:`ymdl.ports` Protocols.

These exist so the fast test layer needs no network, no ffmpeg and no real files beyond a
tmp_path. If a test here has to reach past one of these fakes into private state, that is
a signal the seam is in the wrong place — fix the seam, not the test.
"""

from tests.fakes.downloader import FakeDownloader
from tests.fakes.search import FakeSearch
from tests.fakes.tagger import FakeTagger

__all__ = ["FakeDownloader", "FakeSearch", "FakeTagger"]
