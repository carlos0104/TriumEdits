"""Analysis, transcripts, captions and automatic Reels."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from trium.api.deps import CurrentUser, Db
from trium.api.jobs import JobOut, job_out
from trium.api.media import get_owned_asset
from trium.api.projects import _owned_project
from trium.captions import Cue, to_srt, to_vtt
from trium.db.models import Job, JobStatus, MediaAsset, MediaKind, MediaStatus, ProjectKind, ProjectRevision, User
from trium.jobs import service
from trium.project_format import ProjectDocument, TextClip

router = APIRouter(tags=["automation"])


class AnalysisOut(BaseModel):
    status: str  # none | running | ready | failed
    analysis: dict[str, Any] | None = None
    job: JobOut | None = None


class TranscriptOut(BaseModel):
    status: str
    transcript: dict[str, Any] | None = None
    job: JobOut | None = None


class TranscriptIn(BaseModel):
    language: str | None = Field(default="pt", pattern="^[a-z]{2}$")


class ReelsIn(BaseModel):
    asset_id: uuid.UUID
    count: int = Field(default=3, ge=1, le=10)
    seconds: float = Field(default=30, ge=5, le=90)
    captions: bool = True


def _latest_job(db: Session, user: User, kind: str, asset_id: uuid.UUID) -> Job | None:
    return db.scalar(
        select(Job)
        .where(Job.owner_id == user.id, Job.kind == kind, Job.payload["asset_id"].astext == str(asset_id))
        .order_by(Job.created_at.desc())
        .limit(1)
    )


def _start(db: Session, user: User, kind: str, payload: dict) -> Job:
    job = Job(owner_id=user.id, kind=kind, payload=payload)
    db.add(job)
    db.commit()
    try:
        service.enqueue(db, job)
    except Exception:
        db.rollback()
        service.mark_failed(db, job.id, "Fila de processamento indisponível. Tente de novo em instantes.")
    db.expire_all()
    return db.get(Job, job.id)


def _state(value, job: Job | None) -> str:
    if value is not None:
        return "ready"
    if job is None:
        return "none"
    if job.status in (JobStatus.QUEUED, JobStatus.RUNNING):
        return "running"
    return "failed" if job.status == JobStatus.FAILED else "none"


def _media_asset(db: Session, user: User, asset_id: uuid.UUID) -> MediaAsset:
    asset = get_owned_asset(db, user, asset_id)
    if asset.kind not in (MediaKind.VIDEO, MediaKind.AUDIO):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Só vídeos e áudios podem ser analisados.")
    if asset.status != MediaStatus.READY:
        raise HTTPException(status.HTTP_409_CONFLICT, "O arquivo ainda não está pronto.")
    return asset


@router.get("/media/{asset_id}/analysis", response_model=AnalysisOut)
def get_analysis(asset_id: uuid.UUID, user: CurrentUser, db: Db) -> AnalysisOut:
    asset = get_owned_asset(db, user, asset_id)
    job = _latest_job(db, user, "media.analyze", asset.id)
    return AnalysisOut(status=_state(asset.analysis, job), analysis=asset.analysis, job=job_out(job) if job else None)


@router.post("/media/{asset_id}/analysis", response_model=AnalysisOut, status_code=202, summary="Find silences, scene cuts and loud moments")
def start_analysis(asset_id: uuid.UUID, user: CurrentUser, db: Db) -> AnalysisOut:
    asset = _media_asset(db, user, asset_id)
    current = _latest_job(db, user, "media.analyze", asset.id)
    if asset.analysis is None and not (current and current.status in (JobStatus.QUEUED, JobStatus.RUNNING)):
        current = _start(db, user, "media.analyze", {"asset_id": str(asset.id)})
    asset = get_owned_asset(db, user, asset_id)
    return AnalysisOut(status=_state(asset.analysis, current), analysis=asset.analysis, job=job_out(current) if current else None)


@router.get("/media/{asset_id}/transcript", response_model=TranscriptOut)
def get_transcript(asset_id: uuid.UUID, user: CurrentUser, db: Db) -> TranscriptOut:
    asset = get_owned_asset(db, user, asset_id)
    job = _latest_job(db, user, "media.transcribe", asset.id)
    return TranscriptOut(status=_state(asset.transcript, job), transcript=asset.transcript, job=job_out(job) if job else None)


@router.post("/media/{asset_id}/transcript", response_model=TranscriptOut, status_code=202, summary="Transcribe speech with word timings")
def start_transcript(asset_id: uuid.UUID, body: TranscriptIn, user: CurrentUser, db: Db) -> TranscriptOut:
    asset = _media_asset(db, user, asset_id)
    if asset.kind == MediaKind.VIDEO and asset.has_audio is False:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Este vídeo não tem áudio.")
    current = _latest_job(db, user, "media.transcribe", asset.id)
    if asset.transcript is None and not (current and current.status in (JobStatus.QUEUED, JobStatus.RUNNING)):
        current = _start(db, user, "media.transcribe", {"asset_id": str(asset.id), "language": body.language})
    asset = get_owned_asset(db, user, asset_id)
    return TranscriptOut(status=_state(asset.transcript, current), transcript=asset.transcript, job=job_out(current) if current else None)


@router.post("/reels", response_model=JobOut, status_code=202, summary="Cut a long video into vertical Reels")
def start_reels(body: ReelsIn, user: CurrentUser, db: Db) -> JobOut:
    asset = _media_asset(db, user, body.asset_id)
    if asset.kind != MediaKind.VIDEO:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Escolha um vídeo.")
    if float(asset.duration_seconds or 0) < body.seconds:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "O vídeo é mais curto que a duração pedida para cada Reel.")
    return job_out(_start(db, user, "reels.create", body.model_dump(mode="json")))


def _cues(document: ProjectDocument) -> list[Cue]:
    cues = [
        Cue(c.start, c.start + c.duration, c.text)
        for t in document.tracks
        if t.kind in ("captions", "text") and not t.hidden
        for c in t.clips
        if isinstance(c, TextClip) and c.text.strip()
    ]
    return sorted(cues, key=lambda c: c.start)


@router.get("/projects/{project_id}/captions.{fmt}", summary="Captions of the saved version as SRT or VTT")
def project_captions(project_id: uuid.UUID, fmt: str, user: CurrentUser, db: Db) -> Response:
    if fmt not in ("srt", "vtt"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Formato não suportado.")
    project = _owned_project(db, user, project_id)
    if project.kind != ProjectKind.VIDEO:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "O projeto não tem legendas.")
    revision = db.get(ProjectRevision, project.current_revision_id)
    cues = _cues(ProjectDocument.model_validate(revision.document))
    if not cues:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "O projeto não tem legendas.")
    body = to_srt(cues) if fmt == "srt" else to_vtt(cues)
    media_type = "application/x-subrip" if fmt == "srt" else "text/vtt"
    return Response(
        body,
        media_type=f"{media_type}; charset=utf-8",
        headers={"content-disposition": f'attachment; filename="legendas.{fmt}"'},
    )
