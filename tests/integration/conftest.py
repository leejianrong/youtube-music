"""Gating for the slow layer.

Every test in this directory needs the network and real ffmpeg, so it is opt-in twice
over: the ``network`` marker is deselected by default in ``pyproject.toml``, and even when
selected the tests skip unless ``YMDL_NETWORK_TESTS=1``.

Two locks rather than one because these tests can fail for reasons that have nothing to do
with this code — YouTube changing an extractor, a throttled connection, a video going
private. A check that can go red without a bug behind it must never be able to gate a
push.
"""

from __future__ import annotations

import os
import shutil

import pytest

# Big Buck Bunny: Creative Commons, hosted by the Blender Foundation, and stable for
# years. Override with YMDL_TEST_VIDEO_ID if it ever moves.
DEFAULT_TEST_VIDEO_ID = "aqz-KE-bpKQ"


@pytest.fixture(scope="session")
def network_enabled() -> None:
    if os.environ.get("YMDL_NETWORK_TESTS") != "1":
        pytest.skip("set YMDL_NETWORK_TESTS=1 to run tests that hit YouTube")
    for binary in ("ffmpeg", "ffprobe"):
        if shutil.which(binary) is None:
            pytest.skip(f"{binary} not on PATH")


@pytest.fixture(scope="session")
def test_video_id() -> str:
    return os.environ.get("YMDL_TEST_VIDEO_ID", DEFAULT_TEST_VIDEO_ID)
