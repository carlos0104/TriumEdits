from __future__ import annotations

import tempfile
import uuid
from decimal import Decimal
from pathlib import Path

from celery import shared_task
from loguru import logger

from trium.db.models import Blob, MediaAsset, MediaStatus
from trium.db.session import session_scope
from trium.jobs import service
from trium.media.library import store_derived_file
from trium.media.probe import ProbeError, probe
from trium.media.thumbnails import ThumbnailError, make_thumbnail
from trium.settings import get_settings
from trium.storage import get_blob_store


@shared_task(name="trium.media.probe")
def probe_media(job_id: str) -> dict:
    """Read duration, resolution and streams of an imported file and validate it."""
    jid = uuid.UUID(job_id)
    with session_scope() as session:
        job = service.mark_running(session, jid, stage="probe")
        asset_id = uuid.UUID(job.payload["asset_id"])

    try:
        with session_scope() as session:
            asset = session.get(MediaAsset, asset_id)
            if asset is None:
                raise LookupError("asset no longer exists")
            blob = session.get(Blob, asset.blob_sha256)
            path = get_blob_store().local_path(blob.storage_key)
        result = probe(path, ffprobe=get_settings().ffprobe_path)
    except (ProbeError, LookupError, FileNotFoundError) as exc:
        logger.warning(f"media probe failed for job {job_id}: {exc}")
        with session_scope() as session:
            asset = session.get(MediaAsset, asset_id)
            if asset is not None:
                asset.status = MediaStatus.FAILED
                asset.error_message = str(exc)[:2000]
            service.mark_failed(session, jid, "Arquivo de mídia inválido ou não suportado.")
        return {"status": "failed"}

    with session_scope() as session:
        service.report_progress(session, jid, 0.6, stage="thumbnail")
    thumbnail_sha256 = None
    try:
        with tempfile.TemporaryDirectory(prefix="trium-thumb-") as tmp:
            thumb = make_thumbnail(
                path, Path(tmp) / "thumb.jpg", kind=result.kind, duration_seconds=result.duration_seconds
            )
            with session_scope() as session:
                thumbnail_sha256 = store_derived_file(session, get_blob_store(), thumb, "image/jpeg")
    except ThumbnailError as exc:
        # Audio has no thumbnail; a failed preview must not fail the import.
        logger.info(f"no thumbnail for job {job_id}: {exc}")

    with session_scope() as session:
        asset = session.get(MediaAsset, asset_id)
        asset.thumbnail_sha256 = thumbnail_sha256
        asset.kind = result.kind
        asset.duration_seconds = (
            Decimal(str(round(result.duration_seconds, 3))) if result.duration_seconds is not None else None
        )
        asset.width = result.width
        asset.height = result.height
        asset.fps = result.fps
        asset.has_audio = result.has_audio
        asset.probe = result.raw
        asset.status = MediaStatus.READY
        summary = {
            "kind": result.kind.value,
            "duration_seconds": result.duration_seconds,
            "width": result.width,
            "height": result.height,
        }
        service.mark_succeeded(session, jid, summary)
    return summary


@shared_task(name="trium.render.export")
def export_project(job_id: str) -> dict:
    """Render a project revision to MP4 (runs on the ``render`` queue)."""
    from trium.render.export import run_export

    return run_export(uuid.UUID(job_id))
