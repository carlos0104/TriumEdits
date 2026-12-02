"""Voice studio: synthesize narration with a configured TTS provider into the library."""

from __future__ import annotations

import tempfile
import uuid
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from trium.db.models import MediaAsset, MediaKind, MediaSource, MediaStatus, ProviderUsage, VoiceGeneration
from trium.media.library import store_derived_file
from trium.media.probe import probe
from trium.providers import Capability, TTSProvider, Voice, get_registry
from trium.settings import get_settings
from trium.storage import get_blob_store


def tts_provider(name: str) -> TTSProvider:
    provider = get_registry().get(name)
    if Capability.TTS not in provider.info.capabilities or not isinstance(provider, TTSProvider):
        raise LookupError(f"{name} is not a voice provider")
    return provider


def generate(session: Session, *, owner_id: uuid.UUID, job_id: uuid.UUID, generation_id: uuid.UUID) -> dict:
    generation = session.get(VoiceGeneration, generation_id)
    provider = tts_provider(generation.provider)
    settings = generation.settings or {}
    voice = Voice(id=generation.voice, name=settings.get("voice_name") or generation.voice)
    with tempfile.TemporaryDirectory(prefix="trium-voice-") as tmp:
        output = Path(tmp) / "voz.mp3"
        result = provider.synthesize(generation.text, voice, output, rate=float(settings.get("rate", 1.0)))
        info = probe(result.path, ffprobe=get_settings().ffprobe_path)
        sha = store_derived_file(session, get_blob_store(), result.path, "audio/mpeg")
    asset = session.scalar(
        select(MediaAsset).where(MediaAsset.owner_id == owner_id, MediaAsset.blob_sha256 == sha, MediaAsset.deleted_at.is_(None))
    )
    if asset is None:
        title = " ".join(generation.text.split())[:60] or "Narração"
        asset = MediaAsset(
            owner_id=owner_id,
            blob_sha256=sha,
            kind=MediaKind.AUDIO,
            source=MediaSource.NARRATION,
            status=MediaStatus.READY,
            title=f"Voz: {title}"[:255],
            original_filename="narracao.mp3",
            duration_seconds=Decimal(str(round(info.duration_seconds or 0, 3))),
            has_audio=True,
            probe=info.raw,
        )
        session.add(asset)
        session.flush()
    generation.output_asset_id = asset.id
    session.add(
        ProviderUsage(owner_id=owner_id, provider=provider.info.name, capability="tts",
                      units=Decimal(result.characters), unit="characters", job_id=job_id)
    )
    session.flush()
    return {"asset_id": str(asset.id), "characters": result.characters, "duration_seconds": info.duration_seconds}
