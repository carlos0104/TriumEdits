from decimal import Decimal

from test.trium.conftest import requires_ffmpeg
from trium.db.models import Job, JobStatus, MediaAsset, MediaKind, MediaStatus
from trium.jobs.service import enqueue
from trium.media.library import import_file
from trium.storage import get_blob_store

pytestmark = requires_ffmpeg


def _import(db, user, path, name):
    asset, job = import_file(db, get_blob_store(), owner_id=user.id, path=path, original_filename=name)
    db.commit()
    if job is not None:
        enqueue(db, job)  # eager in tests: runs the real Celery task inline
    return asset, job


def test_upload_is_probed_by_a_background_job(db, user, sample_video):
    asset, job = _import(db, user, sample_video, "Evento 2026.mp4")

    db.expire_all()
    asset = db.get(MediaAsset, asset.id)
    job = db.get(Job, job.id)
    assert job.status is JobStatus.SUCCEEDED
    assert job.progress == 1.0
    assert job.celery_task_id
    assert asset.status is MediaStatus.READY
    assert asset.kind is MediaKind.VIDEO
    assert asset.title == "Evento 2026"
    assert (asset.width, asset.height, asset.has_audio) == (320, 240, True)
    assert abs(asset.duration_seconds - Decimal("1.0")) < Decimal("0.1")


def test_reuploading_the_same_file_reuses_the_asset(db, user, sample_video, tmp_path):
    first, _ = _import(db, user, sample_video, "a.mp4")
    copy = tmp_path / "copia.mp4"
    copy.write_bytes(sample_video.read_bytes())
    second, job = _import(db, user, copy, "copia.mp4")

    assert second.id == first.id
    assert job is None


def test_invalid_file_fails_with_a_readable_message(db, user, tmp_path):
    fake = tmp_path / "nao-e-video.mp4"
    fake.write_bytes(b"not a video at all")
    asset, job = _import(db, user, fake, "nao-e-video.mp4")

    db.expire_all()
    job = db.get(Job, job.id)
    assert job.status is JobStatus.FAILED
    assert job.error_message == "Arquivo de mídia inválido ou não suportado."
    assert db.get(MediaAsset, asset.id).status is MediaStatus.FAILED
