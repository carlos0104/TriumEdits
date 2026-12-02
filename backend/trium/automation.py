"""Automations built on analysis and transcripts: Reels from a long video."""

from __future__ import annotations

import uuid

from loguru import logger
from sqlalchemy.orm import Session

from trium.captions import group_words
from trium.db.models import Blob, MediaAsset, MediaKind, OperationLog, Project, ProjectAsset, ProjectKind, ProjectRevision
from trium.media.analysis import analyze, best_moments
from trium.media.transcribe import TranscriptionUnavailable, transcribe
from trium.project_format import SCHEMA_VERSION, ProjectDocument, new_document
from trium.storage import get_blob_store


def asset_path(session: Session, asset: MediaAsset):
    blob = session.get(Blob, asset.blob_sha256)
    return get_blob_store().local_path(blob.storage_key)


def ensure_analysis(session: Session, asset: MediaAsset) -> dict:
    if asset.analysis is None:
        result = analyze(
            asset_path(session, asset),
            kind=asset.kind.value,
            duration=float(asset.duration_seconds or 0),
            has_audio=bool(asset.has_audio) or asset.kind == MediaKind.AUDIO,
        )
        asset.analysis = result.to_json()
        session.commit()
    return asset.analysis


def ensure_transcript(session: Session, asset: MediaAsset, language: str | None = None) -> dict:
    if asset.transcript is None:
        asset.transcript = transcribe(asset_path(session, asset), language=language)
        session.commit()
    return asset.transcript


def cover_scale(media_w: int, media_h: int, canvas_w: int, canvas_h: int) -> float:
    """Scale (relative to "contain") that makes the media fill the canvas."""
    contain = min(canvas_w / media_w, canvas_h / media_h)
    cover = max(canvas_w / media_w, canvas_h / media_h)
    return round(cover / contain, 4)


# Reels-style captions: big bold words with an outline, the spoken word in yellow.
CAPTION_STYLE = {
    "font_family": "Inter", "font_size": 80, "color": "#FFFFFF", "background": None, "bold": True, "align": "center",
    "animation": "karaoke", "highlight": "#FACC15", "outline": True,
}


def caption_clips(words: list[dict], source_start: float, source_end: float, *, y: float = 0.72) -> list[dict]:
    """Caption text clips for the words inside [source_start, source_end], timed on the new timeline."""
    inside = [w for w in words if w["start"] >= source_start - 0.05 and w["end"] <= source_end + 0.05]
    clips = []
    for i, cue in enumerate(group_words(inside)):
        start = max(0.0, cue.start - source_start)
        end = min(source_end - source_start, cue.end - source_start)
        if end - start < 0.05:
            continue
        clips.append({
            "id": f"cap-{i + 1}",
            "type": "text",
            "text": cue.text,
            "start": round(start, 3),
            "duration": round(end - start, 3),
            "style": dict(CAPTION_STYLE),
            "word_starts": [round(max(0.0, w - source_start - start), 3) for w in cue.word_starts] or None,
            "transform": {"x": 0.5, "y": y, "scale": 1, "rotation": 0, "opacity": 1},
        })
    return clips


def create_reels(session: Session, *, owner_id: uuid.UUID, asset_id: uuid.UUID, count: int, seconds: float, captions: bool) -> dict:
    asset = session.get(MediaAsset, asset_id)
    if asset is None or asset.owner_id != owner_id or asset.deleted_at is not None or asset.kind != MediaKind.VIDEO:
        raise LookupError("vídeo não encontrado")
    duration = float(asset.duration_seconds or 0)
    analysis = ensure_analysis(session, asset)
    moments = best_moments(analysis, duration, count=count, length=seconds)
    words: list[dict] = []
    warning = None
    if captions:
        try:
            words = ensure_transcript(session, asset, language="pt")["words"]
        except TranscriptionUnavailable as exc:
            logger.warning(f"captions skipped: {exc}")
            warning = "Legendas não geradas: o modelo de transcrição não está disponível no servidor."
    width, height = 1080, 1920
    scale = cover_scale(asset.width or width, asset.height or height, width, height)
    project_ids = []
    for index, (start, end) in enumerate(moments, 1):
        doc = new_document("9:16").model_dump(mode="json")
        doc["tracks"][0]["clips"] = [{
            "id": "reel-video",
            "type": "video",
            "asset_id": str(asset.id),
            "start": 0,
            "duration": round(end - start, 3),
            "source_in": start,
            "transform": {"x": 0.5, "y": 0.5, "scale": scale, "rotation": 0, "opacity": 1},
        }]
        if words:
            doc["tracks"][3]["clips"] = caption_clips(words, start, end)
        document = ProjectDocument.model_validate(doc)
        project = Project(owner_id=owner_id, kind=ProjectKind.VIDEO, title=f"{asset.title} · Reel {index}"[:255])
        session.add(project)
        session.flush()
        revision = ProjectRevision(
            project_id=project.id, number=1, schema_version=SCHEMA_VERSION,
            document=document.model_dump(mode="json"), created_by=owner_id,
            message=f"Criado automaticamente do trecho {start:.1f}–{end:.1f} s",
        )
        session.add(revision)
        session.flush()
        project.current_revision_id = revision.id
        session.add(ProjectAsset(project_id=project.id, asset_id=asset.id))
        session.add(OperationLog(user_id=owner_id, project_id=project.id, revision_id=revision.id,
                                 operation="project.created", details={"source": "reels", "asset_id": str(asset.id), "start": start, "end": end}))
        project_ids.append(str(project.id))
    session.commit()
    result = {"project_ids": project_ids, "moments": [[s, e] for s, e in moments], "captions": bool(words)}
    if warning:
        result["warning"] = warning
    return result


__all__ = ["create_reels", "ensure_analysis", "ensure_transcript", "cover_scale", "caption_clips"]
