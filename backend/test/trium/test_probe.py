import pytest

from test.trium.conftest import requires_ffmpeg
from trium.db.models import MediaKind
from trium.media.probe import ProbeError, probe

pytestmark = requires_ffmpeg


def test_video(sample_video):
    result = probe(sample_video)
    assert result.kind is MediaKind.VIDEO
    assert (result.width, result.height) == (320, 240)
    assert result.fps == 25
    assert result.has_audio
    assert result.duration_seconds == pytest.approx(1.0, abs=0.1)


def test_image(sample_image):
    result = probe(sample_image)
    assert result.kind is MediaKind.IMAGE
    assert (result.width, result.height) == (64, 32)
    assert result.duration_seconds is None


def test_audio(sample_audio):
    result = probe(sample_audio)
    assert result.kind is MediaKind.AUDIO
    assert result.width is None
    assert result.duration_seconds == pytest.approx(2.0, abs=0.05)


def test_rejects_files_that_are_not_media(tmp_path):
    fake = tmp_path / "virus.mp4"
    fake.write_bytes(b"MZ\x90\x00 definitely not a video")
    with pytest.raises(ProbeError):
        probe(fake)
