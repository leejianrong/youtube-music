"""A real download must put exactly one finished file into the music directory."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tests.integration.conftest import DEFAULT_TEST_VIDEO_ID
from ymdl.config import Settings, open_library
from ymdl.ports import TrackMeta

pytestmark = pytest.mark.network


def test_only_the_finished_file_reaches_the_music_directory(
    network_enabled: None, tmp_path: Path
) -> None:
    video_id = os.environ.get("YMDL_TEST_VIDEO_ID", DEFAULT_TEST_VIDEO_ID)
    settings = Settings(music_dir=tmp_path / "music", db_path=tmp_path / "library.db")

    with open_library(settings) as library:
        library.add_meta([TrackMeta(video_id=video_id, title="Bunny", artist="Blender")])
        report = library.sync()
        assert [t.filepath for t in report.downloaded] == ["Blender - Bunny.opus"]

    assert [p.name for p in settings.music_dir.iterdir()] == ["Blender - Bunny.opus"]
    assert not list((tmp_path / ".music-staging").rglob("*.opus"))
