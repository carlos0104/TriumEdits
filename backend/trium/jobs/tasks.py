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


def _run_asset_job(job_id: str, stage: str, work) -> dict:
    """Shared wrapper for analysis-type jobs: payload {asset_id}."""
    jid = uuid.UUID(job_id)
    with session_scope() as session:
        job = service.mark_running(session, jid, stage=stage)
        owner_id = job.owner_id
        payload = dict(job.payload)
    try:
        with session_scope() as session:
            result = work(session, owner_id, payload)
            service.mark_succeeded(session, jid, result)
        return result
    except Exception as exc:
        from trium.media.transcribe import TranscriptionUnavailable

        logger.exception(f"job {job_id} ({stage}) failed: {exc}")
        message = {
            TranscriptionUnavailable: "O modelo de transcrição não está disponível no servidor (precisa baixar na primeira vez).",
            LookupError: "Arquivo não encontrado.",
        }.get(type(exc), "Não foi possível concluir a análise.")
        with session_scope() as session:
            service.mark_failed(session, jid, message)
        return {"status": "failed"}


def _owned_asset(session, owner_id, payload):
    asset = session.get(MediaAsset, uuid.UUID(payload["asset_id"]))
    if asset is None or asset.owner_id != owner_id or asset.deleted_at is not None:
        raise LookupError("asset not found")
    return asset


@shared_task(name="trium.media.analyze")
def analyze_media(job_id: str) -> dict:
    from trium.automation import ensure_analysis

    def work(session, owner_id, payload):
        data = ensure_analysis(session, _owned_asset(session, owner_id, payload))
        return {"silences": len(data["silences"]), "scenes": len(data["scenes"])}

    return _run_asset_job(job_id, "analyze", work)


@shared_task(name="trium.media.transcribe")
def transcribe_media(job_id: str) -> dict:
    from trium.automation import ensure_transcript

    def work(session, owner_id, payload):
        data = ensure_transcript(session, _owned_asset(session, owner_id, payload), payload.get("language"))
        return {"words": len(data["words"]), "language": data.get("language")}

    return _run_asset_job(job_id, "transcribe", work)


@shared_task(name="trium.reels.create")
def create_reels_task(job_id: str) -> dict:
    from trium.automation import create_reels

    def work(session, owner_id, payload):
        return create_reels(
            session,
            owner_id=owner_id,
            asset_id=uuid.UUID(payload["asset_id"]),
            count=int(payload["count"]),
            seconds=float(payload["seconds"]),
            captions=bool(payload.get("captions")),
        )

    return _run_asset_job(job_id, "reels", work)


@shared_task(name="trium.voice.generate")
def generate_voice(job_id: str) -> dict:
    from trium.providers import ProviderError
    from trium.voice import generate

    jid = uuid.UUID(job_id)
    with session_scope() as session:
        job = service.mark_running(session, jid, stage="voice")
        owner_id = job.owner_id
        generation_id = uuid.UUID(job.payload["generation_id"])
    try:
        with session_scope() as session:
            result = generate(session, owner_id=owner_id, job_id=jid, generation_id=generation_id)
            service.mark_succeeded(session, jid, result)
        return result
    except Exception as exc:
        logger.exception(f"voice job {job_id} failed: {exc}")
        message = (
            "O provedor de voz recusou ou não respondeu. Confira a chave, o saldo e a conexão do servidor."
            if isinstance(exc, ProviderError)
            else "Não foi possível gerar a voz."
        )
        with session_scope() as session:
            service.mark_failed(session, jid, message)
        return {"status": "failed"}


@shared_task(name="trium.creator.build")
def build_creator_project(job_id: str) -> dict:
    from trium.creator import PlanError, build_project

    jid = uuid.UUID(job_id)
    with session_scope() as session:
        job = service.mark_running(session, jid, stage="creator")
        owner_id = job.owner_id
        payload = dict(job.payload)

    def progress(value: float, stage: str) -> None:
        with session_scope() as s:
            service.report_progress(s, jid, value, stage)

    try:
        with session_scope() as session:
            result = build_project(session, owner_id=owner_id, job_id=jid, plan=payload["plan"], options=payload["options"], progress=progress)
            service.mark_succeeded(session, jid, result)
        return result
    except Exception as exc:
        logger.exception(f"creator job {job_id} failed: {exc}")
        message = "O plano não tem cenas para montar." if isinstance(exc, PlanError) else "Não foi possível montar o vídeo."
        with session_scope() as session:
            service.mark_failed(session, jid, message)
        return {"status": "failed"}


def _run_creator_plan(job_id: str, *, remake: bool) -> dict:
    from trium.api import creator as creator_api

    jid = uuid.UUID(job_id)
    with session_scope() as session:
        job = service.mark_running(session, jid, stage="remake" if remake else "script")
        owner_id = job.owner_id
        request = dict(job.payload.get("request") or {})
    try:
        with session_scope() as session:
            if remake:
                result = creator_api.run_remake(session, owner_id, creator_api.RemakeIn(**request))
            else:
                result = creator_api.run_plan(session, owner_id, creator_api.PlanIn(**request))
            service.mark_succeeded(session, jid, {"plan": result})
        return {"status": "succeeded"}
    except Exception as exc:
        logger.exception(f"creator {'remake' if remake else 'plan'} job {job_id} failed: {exc}")
        _, message = creator_api.error_message(exc, remake=remake)
        with session_scope() as session:
            service.mark_failed(session, jid, message)
        return {"status": "failed"}


@shared_task(name="trium.creator.plan")
def creator_plan_task(job_id: str) -> dict:
    return _run_creator_plan(job_id, remake=False)


@shared_task(name="trium.creator.remake")
def creator_remake_task(job_id: str) -> dict:
    return _run_creator_plan(job_id, remake=True)


@shared_task(name="trium.images.brand_art")
def brand_art_task(job_id: str) -> dict:
    from trium import brand_art
    from trium.providers import get_llm
    from trium.storage import get_blob_store

    jid = uuid.UUID(job_id)
    with session_scope() as session:
        job = service.mark_running(session, jid, stage="style")
        owner_id = job.owner_id
        payload = dict(job.payload)

    def progress(value: float, stage: str) -> None:
        with session_scope() as s:
            service.report_progress(s, jid, value, stage)

    llm = get_llm()
    llm = llm if llm.status().configured and llm.sees_images() else None
    try:
        with session_scope() as session:
            def enqueue(probe_job, asset):
                try:
                    service.enqueue(session, probe_job)
                except Exception as exc:  # the image is saved; only its thumbnail waits
                    logger.warning(f"brand art: could not queue probe for {asset.id}: {type(exc).__name__}")

            result = brand_art.create(session, owner_id=owner_id, payload=payload, store=get_blob_store(), llm=llm,
                                      enqueue=enqueue, progress=progress)
            service.mark_succeeded(session, jid, result)
        return result
    except Exception as exc:
        logger.exception(f"brand art job {job_id} failed: {exc}")
        message = str(exc) if isinstance(exc, brand_art.ArtError) else "Não foi possível criar a arte."
        with session_scope() as session:
            service.mark_failed(session, jid, message)
        return {"status": "failed"}
