"""Automatic creator API: plan (script and scenes) first, then build an editable project."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from loguru import logger
from pydantic import BaseModel, Field, model_validator

from trium.api.automation import _start
from trium.api.deps import CurrentUser, Db
from trium.api.jobs import JobOut, job_out
from trium.db.models import MediaAsset
from trium.creator import PlanError, make_plan
from trium.remake import remake_plan
from trium.providers import ProviderError, get_llm
from trium.providers.llm import explain_provider_error
from trium.voice import tts_provider

router = APIRouter(prefix="/creator", tags=["creator"])

AspectRatio = Literal["9:16", "1:1", "4:5", "16:9"]


class CreatorStatus(BaseModel):
    llm_configured: bool
    llm_reason: str
    llm_provider: str | None
    usage_terms: str


class PlanIn(BaseModel):
    prompt: str = Field(default="", max_length=2000)
    script: str | None = Field(default=None, max_length=8000, description="The user's own script; skips the text model.")
    seconds: int = Field(default=30, ge=10, le=180)
    aspect_ratio: AspectRatio = "9:16"
    asset_ids: list[uuid.UUID] | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _needs_something(self) -> PlanIn:
        if not self.prompt.strip() and not (self.script or "").strip():
            raise ValueError("descreva o vídeo ou escreva o roteiro")
        return self


class Scene(BaseModel):
    narration: str = Field(default="", max_length=600)
    headline: str = Field(default="", max_length=80)
    keywords: list[str] = Field(default_factory=list, max_length=8)
    seconds: float = Field(default=5, ge=1, le=30)
    asset_id: str | None = None
    source_in: float | None = Field(default=None, ge=0, description="Where in the video to start (remake).")


class Material(BaseModel):
    id: str
    kind: str
    title: str
    tags: list[str]
    duration: float | None
    width: int | None
    height: int | None


class PlanOut(BaseModel):
    title: str
    aspect_ratio: AspectRatio
    source: Literal["ai", "script"]
    scenes: list[Scene]
    materials: list[Material]
    notes: str = ""


class VoiceChoice(BaseModel):
    provider: str
    voice_id: str = Field(min_length=1, max_length=255)
    voice_name: str | None = Field(default=None, max_length=255)
    rate: float = Field(default=1.0, ge=0.5, le=2.0)


class BuildIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    aspect_ratio: AspectRatio = "9:16"
    source: Literal["ai", "script"] = "script"
    scenes: list[Scene] = Field(min_length=1, max_length=20)
    voice: VoiceChoice | None = None
    captions: bool = True
    music_asset_id: uuid.UUID | None = None


@router.get("/status", response_model=CreatorStatus)
def creator_status(user: CurrentUser) -> CreatorStatus:
    llm = get_llm()
    state = llm.status()
    return CreatorStatus(
        llm_configured=state.configured, llm_reason=state.reason,
        llm_provider=llm.provider_name() if state.configured else None, usage_terms=llm.info.usage_terms,
    )


def _llm_or_409():
    llm = get_llm()
    state = llm.status()
    if not state.configured:
        raise HTTPException(status.HTTP_409_CONFLICT, state.reason)
    return llm


def run_plan(db, owner_id: uuid.UUID, body: PlanIn) -> dict:
    """Write (or split) the script. Raises ProviderError / PlanError; see ``error_message``."""
    use_script = bool((body.script or "").strip())
    complete = None if use_script else get_llm().complete_json
    plan = make_plan(db, owner_id, prompt=body.prompt, script=body.script, seconds=body.seconds,
                     aspect_ratio=body.aspect_ratio, asset_ids=body.asset_ids, complete=complete)
    return PlanOut(**plan).model_dump(mode="json")


def run_remake(db, owner_id: uuid.UUID, body: RemakeIn) -> dict:
    llm = get_llm()
    plan = remake_plan(
        db, owner_id, asset_id=body.asset_id, seconds=body.seconds, aspect_ratio=body.aspect_ratio, wishes=body.wishes,
        complete=lambda prompt, images: llm.complete_json(prompt, images=images, timeout=180), sees_images=llm.sees_images(),
    )
    return PlanOut(**{k: v for k, v in plan.items() if k != "understood"}).model_dump(mode="json")


def error_message(exc: Exception, *, remake: bool) -> tuple[int, str]:
    """HTTP status and a pt-BR message the person can act on (no keys, no stack traces)."""
    if isinstance(exc, LookupError):
        return status.HTTP_404_NOT_FOUND, "Vídeo não encontrado."
    if isinstance(exc, ProviderError):
        return status.HTTP_502_BAD_GATEWAY, explain_provider_error(exc)
    if isinstance(exc, PlanError):
        if remake:
            return status.HTTP_502_BAD_GATEWAY, f"Não deu para recriar este vídeo: {exc}. Tente de novo."
        return status.HTTP_502_BAD_GATEWAY, "O modelo de texto devolveu um roteiro que não deu para usar. Tente de novo."
    return status.HTTP_500_INTERNAL_SERVER_ERROR, "Não foi possível preparar o roteiro. Tente de novo."


@router.post("/plan", response_model=PlanOut, summary="Write (or split) the script and pick files for each scene")
def create_plan(body: PlanIn, user: CurrentUser, db: Db) -> PlanOut:
    if not (body.script or "").strip():
        _llm_or_409()
    try:
        return PlanOut(**run_plan(db, user.id, body))
    except (ProviderError, PlanError) as exc:
        logger.warning(f"creator plan failed: {exc}")
        code, message = error_message(exc, remake=False)
        raise HTTPException(code, message) from None


class RemakeIn(BaseModel):
    asset_id: uuid.UUID
    wishes: str = Field(default="", max_length=1000, description="What the person wants changed.")
    seconds: int = Field(default=30, ge=10, le=180)
    aspect_ratio: AspectRatio = "9:16"


@router.post("/remake", response_model=PlanOut, summary="Understand a finished video and plan a better version")
def remake(body: RemakeIn, user: CurrentUser, db: Db) -> PlanOut:
    _llm_or_409()
    try:
        return PlanOut(**run_remake(db, user.id, body))
    except (LookupError, ProviderError, PlanError) as exc:
        logger.warning(f"creator remake failed: {exc}")
        code, message = error_message(exc, remake=True)
        raise HTTPException(code, message) from None


# Background versions: the work runs in the worker, so leaving the page does not stop it.
@router.post("/plan/start", response_model=JobOut, status_code=202, summary="Start writing the script in the background")
def start_plan(body: PlanIn, user: CurrentUser, db: Db) -> JobOut:
    if not (body.script or "").strip():
        _llm_or_409()
    return job_out(_start(db, user, "creator.plan", {"request": body.model_dump(mode="json")}))


@router.post("/remake/start", response_model=JobOut, status_code=202, summary="Start a remake in the background")
def start_remake(body: RemakeIn, user: CurrentUser, db: Db) -> JobOut:
    _llm_or_409()
    asset = db.get(MediaAsset, body.asset_id)
    if asset is None or asset.owner_id != user.id or asset.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vídeo não encontrado.")
    return job_out(_start(db, user, "creator.remake", {"request": body.model_dump(mode="json"), "title": asset.title}))


@router.post("/build", response_model=JobOut, status_code=202, summary="Build an editable project from the plan")
def build(body: BuildIn, user: CurrentUser, db: Db) -> JobOut:
    if body.voice:
        try:
            provider = tts_provider(body.voice.provider)
        except LookupError:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Provedor de voz desconhecido.") from None
        state = provider.status()
        if not state.configured:
            raise HTTPException(status.HTTP_409_CONFLICT, state.reason or "Provedor de voz não configurado.")
    payload = {
        "plan": {"title": body.title, "aspect_ratio": body.aspect_ratio, "source": body.source,
                 "scenes": [s.model_dump() for s in body.scenes]},
        "options": {
            "voice": body.voice.model_dump() if body.voice else None,
            "captions": body.captions,
            "music_asset_id": str(body.music_asset_id) if body.music_asset_id else None,
        },
    }
    return job_out(_start(db, user, "creator.build", payload))
