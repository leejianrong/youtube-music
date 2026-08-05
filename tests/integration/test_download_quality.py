"""The guard on the project's central promise: no re-encoding, ever.

Everything else this tool does is convenience. The one thing it must get right is not
degrading the audio, and that property is invisible — a transcoded file plays perfectly,
reports its codec as ``opus``, and looks entirely normal in the table.

Method: download the reference stream with no postprocessing, download the same video
through the real pipeline, and compare the **compressed audio packets** of each. Copying a
stream into a new container leaves every compressed byte untouched; re-encoding always
changes them.

Two things this test learned the hard way, both worth keeping:

- The reference download must use ``base_options()``, the same options the adapter uses.
  Selecting a stream under different options compares different audio, and a test that
  compares different audio can only mislead. This mattered in practice: an
  ``extractor_args`` override in the adapter caused yt-dlp to offer no Opus formats at
  all, so the selector fell through to progressive AAC and the postprocessor transcoded
  it. The comparison caught it; a same-options comparison would have caught it sooner.
- Compare compressed packets, not decoded PCM. Opus stores its leading padding as
  ``CodecDelay`` in WebM and as pre-skip in Ogg, so a genuine copy can decode to a
  slightly different number of leading samples.

See ADR 0001. If this test fails, the fix is never to relax the assertion.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ymdl.adapters.probe import audio_payload_bytes, compressed_payload_md5, ffprobe_audio
from ymdl.adapters.ytdl import (
    FORMAT_SELECTOR,
    SUSPICIOUSLY_LOW_KBPS,
    YtDlpDownloader,
    base_options,
)

pytestmark = pytest.mark.network


@pytest.fixture(scope="module")
def raw_stream(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The reference: the source stream, with no postprocessors at all."""
    request.getfixturevalue("network_enabled")
    video_id = request.getfixturevalue("test_video_id")

    from yt_dlp import YoutubeDL

    directory = tmp_path_factory.mktemp("raw")
    opts = {
        **base_options(),  # identical selection to the adapter — see the module docstring
        "format": FORMAT_SELECTOR,
        "outtmpl": str(directory / "raw.%(ext)s"),
        "noplaylist": True,
        "postprocessors": [],
    }
    with YoutubeDL(opts) as ydl:
        ydl.download([f"https://www.youtube.com/watch?v={video_id}"])

    files = list(directory.glob("raw.*"))
    assert files, "reference download produced no file"
    return files[0]


@pytest.fixture(scope="module")
def pipeline_output(
    request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory
) -> Path:
    """The same video through the real adapter."""
    request.getfixturevalue("network_enabled")
    video_id = request.getfixturevalue("test_video_id")

    directory = tmp_path_factory.mktemp("pipeline")
    downloader = YtDlpDownloader(sleep_interval=0, max_sleep_interval=0)
    result = downloader.download(video_id, directory, "Test Artist - Test Song")

    assert result.filepath.exists()
    return result.filepath


def test_the_reference_stream_is_opus(raw_stream: Path) -> None:
    """Establishes the premise.

    If YouTube stops offering Opus for this video, the comparison below would pass
    trivially while proving nothing, so assert the premise separately.
    """
    assert ffprobe_audio(raw_stream).codec == "opus"


def test_output_is_an_opus_file(pipeline_output: Path) -> None:
    assert pipeline_output.suffix == ".opus"
    assert ffprobe_audio(pipeline_output).codec == "opus"


def test_audio_is_remuxed_not_re_encoded(raw_stream: Path, pipeline_output: Path) -> None:
    """The load-bearing assertion.

    Identical compressed packets mean the stream was copied verbatim into the new
    container. If this goes red, something started decoding and re-encoding, and every
    download since that change has silently lost quality for nothing.
    """
    assert compressed_payload_md5(pipeline_output) == compressed_payload_md5(raw_stream), (
        "compressed audio differs from the source stream, so the download was re-encoded "
        "rather than remuxed — see docs/adr/0001-opus-remux-never-transcode.md"
    )


def test_not_one_compressed_byte_is_lost(raw_stream: Path, pipeline_output: Path) -> None:
    """A second, coarser reading of the same property.

    Kept because it is the one that produces a legible failure: a byte count off by
    millions says "transcoded" at a glance, where two differing hashes do not.
    """
    assert audio_payload_bytes(pipeline_output) == audio_payload_bytes(raw_stream)


def test_bitrate_is_recorded_and_plausible(pipeline_output: Path) -> None:
    """Opus in Ogg often reports no per-stream bitrate, so the adapter derives it from
    filesize and duration. Verify that fallback produces a real number, and one above the
    threshold that would mean a transcode happened."""
    info = ffprobe_audio(pipeline_output)
    assert info.bitrate_kbps is not None
    assert SUSPICIOUSLY_LOW_KBPS <= info.bitrate_kbps <= 400


def test_cover_art_is_embedded(pipeline_output: Path) -> None:
    """Opus cover art needs the WebP thumbnail converted to JPEG first, so this silently
    produces an art-less file if the conversion postprocessor is dropped."""
    import mutagen

    audio = mutagen.File(pipeline_output)
    assert audio is not None
    assert "metadata_block_picture" in audio, "no embedded cover art"


def test_probe_resolves_metadata_without_downloading(
    network_enabled: None, test_video_id: str, tmp_path: Path
) -> None:
    downloader = YtDlpDownloader()
    metas = downloader.probe(f"https://www.youtube.com/watch?v={test_video_id}")

    assert len(metas) == 1
    assert metas[0].video_id == test_video_id
    assert metas[0].title
    assert metas[0].artist
    assert list(tmp_path.iterdir()) == []  # nothing written
