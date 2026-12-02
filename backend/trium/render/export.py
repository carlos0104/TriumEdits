"""Run an export job: document -> MP4 -> new library asset."""

from __future__ import annotations

import re
import unicodedata
import subprocess
import tempfile
import time
import uuid
from decimal import Decimal
from pathlib import Path

from loguru import logger
from sqlalchemy import select

from trium.db.models import Blob, Export, Job, MediaAsset, MediaKind, MediaSource, MediaStatus, Project, ProjectRevision
from trium.db.session import session_scope
from trium.jobs import service
from trium.media.library import store_derived_file
from trium.media.probe import probe
from trium.media.thumbnails import ThumbnailError, make_thumbnail
from trium.project_format import ProjectDocument
from trium.render.graph import MediaInput, RenderError, build_render, parse_progress
from trium.render.settings import ExportSettings
from trium.render.text import FontNotFound, render_text
from trium.settings import get_settings
from trium.storage import get_blob_store

GENERIC_FAILURE = "Não foi possível exportar o vídeo. Tente de novo; se continuar, verifique os arquivos do projeto."


def _slug(title: str) -> str:
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    cleaned = re.sub(r"[^A-Za-z0-9\- ]+", "", ascii_title).strip().replace(" ", "-")
    return (cleaned or "video")[:80]


def _load(job_id: uuid.UUID):
    """Collect everything the render needs in one short transaction."""
    with session_scope() as session:
        job = session.get(Job, job_id)
        export = session.get(Export, uuid.UUID(job.payload["export_id"]))
        revision = session.get(ProjectRevision, export.revision_id)
        project = session.get(Project, export.project_id)
        doc = ProjectDocument.model_validate(revision.document)
        ids = doc.asset_ids()
        rows = session.execute(
            select(MediaAsset, Blob)
            .join(Blob, Blob.sha256 == MediaAsset.blob_sha256)
            .where(MediaAsset.id.in_(ids), MediaAsset.owner_id == project.owner_id)
        ).all() if ids else []
        store = get_blob_store()
        media = {}
        for asset, blob in rows:
            if asset.status != MediaStatus.READY:
                raise RenderError(f"O arquivo “{asset.title}” ainda não está pronto.")
            media[asset.id] = MediaInput(
                path=store.local_path(blob.storage_key),
                kind=asset.kind.value,
                width=asset.width,
                height=asset.height,
                has_audio=bool(asset.has_audio) if asset.kind == MediaKind.VIDEO else asset.kind == MediaKind.AUDIO,
                duration=float(asset.duration_seconds) if asset.duration_seconds is not None else None,
            )
        settings = ExportSettings.model_validate({k: v for k, v in (export.settings or {}).items() if k in ExportSettings.model_fields})
        return export.id, settings, project.owner_id, project.title, doc, media


def _run_ffmpeg(job_id: uuid.UUID, args: list[str], total: float, log_path: Path) -> None:
    deadline = time.monotonic() + max(600.0, total * 20)
    # stderr goes to a file: a full pipe would block FFmpeg.
    log = open(log_path, "w")
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=log, text=True)
    last_report = 0.0
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            fraction = parse_progress(line.strip(), total)
            now = time.monotonic()
            if fraction is not None and now - last_report > 1.0:
                with session_scope() as session:
                    service.report_progress(session, job_id, 0.05 + fraction * 0.85, stage="render")
                last_report = now
            if now > deadline:
                proc.kill()
                raise RuntimeError("ffmpeg timed out")
        proc.wait(timeout=max(1.0, deadline - time.monotonic()))
    finally:
        if proc.poll() is None:
            proc.kill()
        log.close()
    if proc.returncode != 0:
        tail = log_path.read_text(errors="replace").splitlines()[-15:]
        raise RuntimeError("ffmpeg failed: " + " | ".join(tail))


def run_export(job_id: uuid.UUID) -> dict:
    with session_scope() as session:
        service.mark_running(session, job_id, stage="prepare")
    try:
        export_id, settings, owner_id, title, doc, media = _load(job_id)
        with tempfile.TemporaryDirectory(prefix="trium-render-") as tmp:
            tmp_path = Path(tmp)
            extension = "webm" if settings.format == "webm" else "mp4"
            output = tmp_path / f"export.{extension}"
            plan = build_render(doc, media, output, settings=settings, text_dir=tmp_path, ffmpeg="ffmpeg")
            for clip, png, active in plan.text_images:
                render_text(clip, doc.canvas.width, png, active)
            _run_ffmpeg(job_id, plan.args, plan.duration, tmp_path / "ffmpeg.log")

            with session_scope() as session:
                service.report_progress(session, job_id, 0.92, stage="library")
            info = probe(output, ffprobe=get_settings().ffprobe_path)
            store = get_blob_store()
            with session_scope() as session:
                sha = store_derived_file(session, store, output, plan.resolved.mime)
                thumb_sha = None
                try:
                    thumb = make_thumbnail(output, tmp_path / "thumb.jpg", kind=MediaKind.VIDEO, duration_seconds=info.duration_seconds)
                    thumb_sha = store_derived_file(session, store, thumb, "image/jpeg")
                except ThumbnailError:
                    pass
                asset = session.scalar(
                    select(MediaAsset).where(
                        MediaAsset.owner_id == owner_id, MediaAsset.blob_sha256 == sha, MediaAsset.deleted_at.is_(None)
                    )
                )
                if asset is None:
                    asset = MediaAsset(
                        owner_id=owner_id,
                        blob_sha256=sha,
                        thumbnail_sha256=thumb_sha,
                        kind=MediaKind.VIDEO,
                        source=MediaSource.EXPORT,
                        status=MediaStatus.READY,
                        title=f"{title} (exportado)"[:255],
                        original_filename=f"{_slug(title)}.{extension}",
                        duration_seconds=Decimal(str(round(info.duration_seconds or 0, 3))),
                        width=info.width,
                        height=info.height,
                        fps=info.fps,
                        has_audio=info.has_audio,
                        probe=info.raw,
                    )
                    session.add(asset)
                    session.flush()
                export = session.get(Export, export_id)
                export.output_asset_id = asset.id
                result = {"asset_id": str(asset.id), "width": info.width, "height": info.height, "duration_seconds": info.duration_seconds}
                service.mark_succeeded(session, job_id, result)
        return result
    except RenderError as exc:
        with session_scope() as session:
            service.mark_failed(session, job_id, str(exc))
        return {"status": "failed"}
    except FontNotFound as exc:
        logger.error(f"export {job_id}: {exc}")
        with session_scope() as session:
            service.mark_failed(session, job_id, "Fonte de texto ausente no servidor de exportação.")
        return {"status": "failed"}
    except Exception as exc:  # report generically; details stay in the worker log
        logger.exception(f"export {job_id} failed: {exc}")
        with session_scope() as session:
            service.mark_failed(session, job_id, GENERIC_FAILURE)
        return {"status": "failed"}
