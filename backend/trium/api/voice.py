"""Voice studio API. Keys stay on the server; the browser only sees provider names."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from loguru import logger
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from trium.api.deps import CurrentUser, Db
from trium.api.jobs import JobOut, job_out
from trium.api.media import AssetOut, asset_out, get_owned_asset
from trium.db.models import Job, ProviderUsage, VoiceGeneration
from trium.jobs import service
from trium.providers import Capability, ProviderError, get_registry
from trium.voice import tts_provider

router = APIRouter(prefix="/voice", tags=["voice"])

MAX_CHARS = 5000


class VoiceProviderOut(BaseModel):
    name: str
    display_name: str
    configured: bool
    reason: str
    usage_terms: str
    characters_this_month: int
    account: str = ""


class VoiceOut(BaseModel):
    id: str
    name: str
    language: str | None


class VoiceCatalogOut(BaseModel):
    voices: list[VoiceOut]
    note: str = ""


class GenerateIn(BaseModel):
    provider: str = Field(max_length=64)
    voice_id: str = Field(min_length=1, max_length=255)
    voice_name: str | None = Field(default=None, max_length=255)
    text: str = Field(min_length=1, max_length=MAX_CHARS)
    rate: float = Field(default=1.0, ge=0.5, le=2.0)


class GenerationOut(BaseModel):
    id: uuid.UUID
    provider: str
    voice: str
    voice_name: str | None
    text: str
    created_at: datetime
    job: JobOut | None
    asset: AssetOut | None


@router.get("/providers", response_model=list[VoiceProviderOut])
def voice_providers(user: CurrentUser, db: Db) -> list[VoiceProviderOut]:
    month_start = func.date_trunc("month", func.now())
    used = dict(
        db.execute(
            select(ProviderUsage.provider, func.coalesce(func.sum(ProviderUsage.units), 0))
            .where(ProviderUsage.owner_id == user.id, ProviderUsage.capability == "tts", ProviderUsage.created_at >= month_start)
            .group_by(ProviderUsage.provider)
        ).all()
    )
    out = []
    for provider in get_registry().for_capability(Capability.TTS, configured_only=False):
        state = provider.status()
        out.append(VoiceProviderOut(
            name=provider.info.name, display_name=provider.info.display_name, configured=state.configured,
            reason=state.reason, usage_terms=provider.info.usage_terms,
            characters_this_month=int(used.get(provider.info.name, 0)),
            account=_account(provider) if state.configured else "",
        ))
    return out


def _account(provider) -> str:
    try:
        return provider.account_summary()
    except Exception as exc:  # never break the page because the plan could not be read
        logger.warning(f"voice account summary failed for {provider.info.name}: {type(exc).__name__}")
        return ""


def _catalog(name: str) -> VoiceCatalogOut:
    try:
        provider = tts_provider(name)
        voices, note = provider.voice_catalog()
    except LookupError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Provedor desconhecido.") from None
    except ProviderError as exc:
        message = str(exc).split(": ", 1)[-1]
        raise HTTPException(status.HTTP_409_CONFLICT, message) from None
    except Exception as exc:
        logger.warning(f"voice list failed for {name}: {type(exc).__name__}: {exc}")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Não foi possível listar as vozes agora. Tente de novo em instantes.") from None
    if not voices and not note:
        note = "Este provedor não devolveu nenhuma voz."
    return VoiceCatalogOut(voices=[VoiceOut(id=v.id, name=v.name, language=v.language) for v in voices], note=note)


@router.get("/providers/{name}/voices", response_model=list[VoiceOut])
def provider_voices(name: str, user: CurrentUser) -> list[VoiceOut]:
    return _catalog(name).voices


@router.get("/providers/{name}/catalog", response_model=VoiceCatalogOut, summary="Voices plus a note explaining fallbacks")
def provider_catalog(name: str, user: CurrentUser) -> VoiceCatalogOut:
    return _catalog(name)


def _generation_out(db, user, g: VoiceGeneration) -> GenerationOut:
    job = db.get(Job, g.job_id) if g.job_id else None
    asset = None
    if g.output_asset_id:
        try:
            asset = asset_out(get_owned_asset(db, user, g.output_asset_id))
        except HTTPException:
            asset = None
    return GenerationOut(
        id=g.id, provider=g.provider, voice=g.voice, voice_name=(g.settings or {}).get("voice_name"),
        text=g.text, created_at=g.created_at, job=job_out(job) if job else None, asset=asset,
    )


@router.post("/generations", response_model=GenerationOut, status_code=202, summary="Narrate text into the library")
def create_generation(body: GenerateIn, user: CurrentUser, db: Db) -> GenerationOut:
    try:
        provider = tts_provider(body.provider)
    except LookupError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Provedor desconhecido.") from None
    state = provider.status()
    if not state.configured:
        raise HTTPException(status.HTTP_409_CONFLICT, state.reason or "Provedor não configurado.")
    generation = VoiceGeneration(
        owner_id=user.id, provider=body.provider, voice=body.voice_id, text=body.text.strip(),
        settings={"rate": body.rate, "voice_name": body.voice_name},
    )
    db.add(generation)
    db.flush()
    job = Job(owner_id=user.id, kind="voice.generate", payload={"generation_id": str(generation.id)})
    db.add(job)
    db.flush()
    generation.job_id = job.id
    db.commit()
    try:
        service.enqueue(db, job)
    except Exception:
        db.rollback()
        service.mark_failed(db, job.id, "Fila de processamento indisponível. Tente de novo em instantes.")
    db.expire_all()
    return _generation_out(db, user, db.get(VoiceGeneration, generation.id))


@router.get("/generations", response_model=list[GenerationOut])
def list_generations(user: CurrentUser, db: Db) -> list[GenerationOut]:
    rows = db.scalars(
        select(VoiceGeneration).where(VoiceGeneration.owner_id == user.id).order_by(VoiceGeneration.created_at.desc()).limit(30)
    )
    return [_generation_out(db, user, g) for g in rows]
