"""Automatic creator: from a description (or the user's own script) to an editable video project.

Two steps, so the person sees and can fix the plan before anything is built:

1. ``make_plan`` — the text model writes title, narration and scenes (or the
   user's script is split into scenes), and each scene gets a matching file from
   the user's library.
2. ``build_project`` (worker job ``creator.build``) — narrates with the chosen
   voice, lays scenes, on-screen titles, captions and music on the timeline and
   saves a normal project that opens in the editor.
"""

from __future__ import annotations

import json
import re
import unicodedata
import uuid
from dataclasses import dataclass

from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from trium.db.models import (
    MediaAsset,
    MediaKind,
    MediaStatus,
    OperationLog,
    Project,
    ProjectAsset,
    ProjectKind,
    ProjectRevision,
    VoiceGeneration,
)
from trium.project_format import ASPECT_SIZES, SCHEMA_VERSION, ProjectDocument, new_document

WORDS_PER_SECOND = 2.5  # comfortable pt-BR narration pace
MIN_SCENE, MAX_SCENE = 2.0, 15.0
MAX_SCENES = 20


class PlanError(ValueError):
    """The text model answered something that is not a usable plan."""


@dataclass
class Material:
    id: str
    kind: str
    title: str
    tags: list[str]
    duration: float | None
    width: int | None
    height: int | None


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def _tokens(text: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", _fold(text)) if len(t) > 2}


def list_materials(session: Session, owner_id: uuid.UUID, asset_ids: list[uuid.UUID] | None = None) -> list[Material]:
    query = select(MediaAsset).where(
        MediaAsset.owner_id == owner_id,
        MediaAsset.deleted_at.is_(None),
        MediaAsset.status == MediaStatus.READY,
        MediaAsset.kind.in_([MediaKind.VIDEO, MediaKind.IMAGE]),
    )
    if asset_ids:
        query = query.where(MediaAsset.id.in_(asset_ids))
    rows = session.scalars(query.order_by(MediaAsset.created_at.desc()).limit(200)).all()
    return [
        Material(
            id=str(a.id), kind=a.kind.value, title=a.title, tags=sorted(t.name for t in a.tags),
            duration=float(a.duration_seconds) if a.duration_seconds is not None else None,
            width=a.width, height=a.height,
        )
        for a in rows
    ]


def match_materials(scenes: list[dict], materials: list[Material]) -> list[dict]:
    """Give every scene a file: the model's pick if valid, else the best keyword match, else round-robin."""
    by_id = {m.id: m for m in materials}
    used: set[str] = set()
    for scene in scenes:
        if scene.get("asset_id") in by_id:
            used.add(scene["asset_id"])
    for index, scene in enumerate(scenes):
        if scene.get("asset_id") in by_id or not materials:
            continue
        wanted = _tokens(" ".join(scene.get("keywords", [])) + " " + scene.get("headline", "") + " " + scene.get("narration", ""))
        best, best_score = None, 0
        for m in materials:
            score = len(wanted & _tokens(m.title + " " + " ".join(m.tags))) * 2 - (1 if m.id in used else 0)
            if score > best_score:
                best, best_score = m, score
        if best is None:
            unused = [m for m in materials if m.id not in used]
            best = (unused or materials)[index % len(unused or materials)]
        scene["asset_id"] = best.id
        used.add(best.id)
    return scenes


def _estimate_seconds(text: str) -> float:
    words = len(text.split())
    return round(min(MAX_SCENE, max(MIN_SCENE, words / WORDS_PER_SECOND + 0.6)), 1)


def split_script(script: str) -> list[dict]:
    """Turn the user's own script into scenes of one to a few sentences (about 4–8 s each)."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+|\n+", script) if s.strip()]
    scenes: list[dict] = []
    current = ""
    for sentence in sentences:
        candidate = f"{current} {sentence}".strip()
        if current and len(candidate.split()) / WORDS_PER_SECOND > 8:
            scenes.append(current)
            current = sentence
        else:
            current = candidate
    if current:
        scenes.append(current)
    return [{"narration": text, "headline": "", "keywords": [], "seconds": _estimate_seconds(text)} for text in scenes[:MAX_SCENES]]


PROMPT = """Você é roteirista de vídeos curtos para redes sociais no Brasil.
Escreva um roteiro em português do Brasil para o pedido abaixo.

Pedido: {prompt}
Formato: vídeo {aspect} com cerca de {seconds} segundos.
Arquivos disponíveis na biblioteca da pessoa (use o número para escolher o visual de cada cena; não invente arquivos):
{catalog}

Responda SOMENTE com JSON válido, sem comentários, neste formato:
{{"title": "nome curto do projeto",
  "scenes": [{{"narration": "frase falada na cena", "headline": "texto curto na tela (até 6 palavras) ou vazio",
               "keywords": ["palavras", "para", "achar", "imagens"], "file": número ou null}}]}}

Regras: {min_scenes} a {max_scenes} cenas; cada narração com 8 a 20 palavras; não use dados, preços, datas ou nomes
que não estejam no pedido (deixe entre colchetes, ex.: [data do evento], para a pessoa completar)."""


def _parse_json(text: str) -> dict:
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        text = fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise PlanError("o modelo não devolveu JSON")
    body = text[start : end + 1]
    for candidate in (body, re.sub(r",\s*([}\]])", r"\1", body)):  # also forgive trailing commas
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError as exc:
            error = exc
            continue
        if isinstance(data, dict):
            return data
        error = "não é um objeto"
    raise PlanError(f"JSON inválido: {error}")


def ai_scenes(complete, prompt: str, seconds: int, aspect: str, materials: list[Material]) -> tuple[str, list[dict]]:
    catalog = "\n".join(
        f"{i + 1}. {m.kind} “{m.title}”" + (f" (tags: {', '.join(m.tags)})" if m.tags else "") for i, m in enumerate(materials[:60])
    ) or "(nenhum arquivo; o vídeo usará fundo e textos)"
    n = max(2, round(seconds / 6))
    request = PROMPT.format(prompt=prompt, aspect=aspect, seconds=seconds, catalog=catalog, min_scenes=max(2, n - 1), max_scenes=min(MAX_SCENES, n + 2))
    raw = None
    for attempt in range(2):
        answer = complete(request)
        try:
            data = _parse_json(answer)
            raw = data.get("scenes")
            if not isinstance(raw, list) or not raw:
                raise PlanError("o roteiro veio sem cenas")
            break
        except PlanError as exc:
            # Keep a short sample of the answer: it is the only clue when a model misbehaves.
            logger.warning(f"creator: resposta inutilizável (tentativa {attempt + 1}): {exc}; início: {str(answer)[:300]!r}")
            if attempt:
                raise
            request += "\n\nATENÇÃO: responda apenas com o objeto JSON pedido, completo e válido, sem texto antes ou depois."
    scenes = []
    for item in raw[:MAX_SCENES]:
        if not isinstance(item, dict):
            continue
        narration = str(item.get("narration") or "").strip()[:600]
        headline = str(item.get("headline") or "").strip()[:80]
        if not narration and not headline:
            continue
        keywords = [str(k)[:40] for k in item.get("keywords") or [] if str(k).strip()][:8]
        scene = {"narration": narration, "headline": headline, "keywords": keywords, "seconds": _estimate_seconds(narration or headline)}
        file_number = item.get("file")
        if isinstance(file_number, int) and 1 <= file_number <= min(60, len(materials)):
            scene["asset_id"] = materials[file_number - 1].id
        scenes.append(scene)
    if not scenes:
        raise PlanError("o roteiro veio sem cenas")
    title = str(data.get("title") or "").strip()[:120]
    return title, scenes


def make_plan(session: Session, owner_id: uuid.UUID, *, prompt: str, script: str | None, seconds: int, aspect_ratio: str,
              asset_ids: list[uuid.UUID] | None, complete=None) -> dict:
    materials = list_materials(session, owner_id, asset_ids)
    if script and script.strip():
        scenes = split_script(script)
        title = " ".join(prompt.split()[:8]) or " ".join(script.split()[:6])
        source = "script"
    else:
        if complete is None:
            raise PlanError("sem modelo de texto")
        title, scenes = ai_scenes(complete, prompt, seconds, aspect_ratio, materials)
        source = "ai"
    match_materials(scenes, materials)
    return {
        "title": title or "Vídeo criado automaticamente",
        "aspect_ratio": aspect_ratio,
        "source": source,
        "scenes": scenes,
        "materials": [m.__dict__ for m in materials],
    }


# --- building the project -----------------------------------------------------------------


def _chunks(words: list[str], size: int = 4) -> list[str]:
    return [" ".join(words[i : i + size]) for i in range(0, len(words), size)]


CAPTION_STYLE = {
    "font_family": "Inter", "font_size": 72, "color": "#FFFFFF", "background": None, "bold": True, "align": "center",
    "animation": "karaoke", "highlight": "#FACC15", "outline": True,
}
HEADLINE_STYLE = {"font_family": "Inter", "font_size": 96, "color": "#FFFFFF", "background": "#2264FCCC", "bold": True, "align": "center"}


def approximate_captions(scenes: list[dict], starts: list[float], durations: list[float], y: float) -> list[dict]:
    """Captions from the scene text, spread evenly over each scene (used when there is no transcript)."""
    clips = []
    for scene, start, duration in zip(scenes, starts, durations):
        parts = _chunks(scene.get("narration", "").split())
        if not parts:
            continue
        step = duration / len(parts)
        for j, text in enumerate(parts):
            clips.append({
                "id": f"cap-{len(clips) + 1}", "type": "text", "text": text,
                "start": round(start + j * step, 3), "duration": round(max(0.2, step - 0.02), 3),
                "style": CAPTION_STYLE, "transform": {"x": 0.5, "y": y, "scale": 1, "rotation": 0, "opacity": 1},
            })
    return clips


def _narrate(session: Session, owner_id: uuid.UUID, job_id: uuid.UUID, text: str, voice: dict) -> tuple[MediaAsset, float]:
    from trium.voice import generate

    generation = VoiceGeneration(
        owner_id=owner_id, provider=voice["provider"], voice=voice["voice_id"], text=text,
        settings={"rate": float(voice.get("rate", 1.0)), "voice_name": voice.get("voice_name"), "source": "creator"},
        job_id=job_id,
    )
    session.add(generation)
    session.flush()
    result = generate(session, owner_id=owner_id, job_id=job_id, generation_id=generation.id)
    asset = session.get(MediaAsset, uuid.UUID(result["asset_id"]))
    return asset, float(result.get("duration_seconds") or asset.duration_seconds or 0)


def build_project(session: Session, *, owner_id: uuid.UUID, job_id: uuid.UUID, plan: dict, options: dict, progress=None) -> dict:
    from trium.automation import caption_clips, cover_scale, ensure_transcript
    from trium.media.transcribe import TranscriptionUnavailable

    report = progress or (lambda *_: None)
    warnings: list[str] = []
    aspect = plan.get("aspect_ratio", "9:16")
    width, height = ASPECT_SIZES[aspect]
    scenes = [s for s in plan["scenes"] if (s.get("narration") or s.get("headline"))][:MAX_SCENES]
    if not scenes:
        raise PlanError("o plano não tem cenas")

    owned = {
        a.id: a
        for a in session.scalars(
            select(MediaAsset).where(MediaAsset.owner_id == owner_id, MediaAsset.deleted_at.is_(None), MediaAsset.status == MediaStatus.READY)
        )
    }

    # 1. Narration sets the pace when there is one.
    narration_asset = None
    narration_length = 0.0
    full_text = " ".join(s.get("narration", "") for s in scenes).strip()
    if options.get("voice") and full_text:
        report(0.1, "narration")
        try:
            narration_asset, narration_length = _narrate(session, owner_id, job_id, full_text, options["voice"])
        except Exception as exc:  # provider refused, network, quota
            logger.warning(f"creator narration failed: {exc}")
            warnings.append("A narração não foi gerada (o provedor de voz recusou ou não respondeu). O vídeo foi montado sem voz.")
    durations = [float(min(MAX_SCENE, max(MIN_SCENE, s.get("seconds") or _estimate_seconds(s.get("narration", ""))))) for s in scenes]
    if narration_asset is not None and narration_length > 0:
        weights = [max(1, len(s.get("narration", "").split())) for s in scenes]
        total = sum(weights)
        durations = [round(narration_length * w / total, 3) for w in weights]
    starts = [round(sum(durations[:i]), 3) for i in range(len(durations))]
    total_length = round(sum(durations), 3)

    # 2. Visuals.
    report(0.4, "layout")
    doc = new_document(aspect).model_dump(mode="json")
    doc["tracks"].insert(2, {"id": "text-1", "kind": "text", "name": "Títulos", "muted": False, "locked": False, "hidden": False, "clips": [], "transitions": []})
    doc["tracks"].insert(4, {"id": "audio-2", "kind": "audio", "name": "Música", "muted": False, "locked": False, "hidden": False, "clips": [], "transitions": []})
    video_track, text_track, narration_track, music_track, captions_track = (doc["tracks"][i] for i in (0, 2, 3, 4, 5))
    used_assets: set[uuid.UUID] = set()
    for i, (scene, start, duration) in enumerate(zip(scenes, starts, durations)):
        asset = owned.get(uuid.UUID(scene["asset_id"])) if scene.get("asset_id") else None
        if asset is not None and asset.kind in (MediaKind.VIDEO, MediaKind.IMAGE):
            clip = {
                "id": f"cena-{i + 1}", "type": asset.kind.value, "asset_id": str(asset.id),
                "start": start, "duration": duration, "source_in": 0,
                "transform": {"x": 0.5, "y": 0.5, "scale": cover_scale(asset.width or width, asset.height or height, width, height), "rotation": 0, "opacity": 1},
            }
            if asset.kind == MediaKind.VIDEO:
                length = float(asset.duration_seconds or 0)
                clip["volume"] = 0.0 if narration_asset is not None else 1.0
                chosen_in = scene.get("source_in")
                if isinstance(chosen_in, (int, float)) and length:
                    # A moment picked from this video (remake): start there, slow down if it runs out.
                    clip["source_in"] = round(max(0.0, min(float(chosen_in), length - 0.5)), 3)
                    left = length - clip["source_in"]
                    if left < duration:
                        speed = max(0.5, round(left / duration, 3))
                        clip["speed"] = speed
                        clip["duration"] = round(min(duration, left / speed), 3)
                elif length and length < duration:
                    # Slow a short clip down (not below half speed) instead of leaving a gap.
                    speed = max(0.5, round(length / duration, 3))
                    clip["speed"] = speed
                    clip["duration"] = round(min(duration, length / speed), 3)
                elif length > duration * 2:
                    clip["source_in"] = round(min(length - duration, length * 0.15), 3)
            video_track["clips"].append(clip)
            used_assets.add(asset.id)
        if scene.get("headline"):
            text_track["clips"].append({
                "id": f"titulo-{i + 1}", "type": "text", "text": scene["headline"], "start": start, "duration": duration,
                "style": HEADLINE_STYLE, "transform": {"x": 0.5, "y": 0.2, "scale": 1, "rotation": 0, "opacity": 1},
            })
    clip_ids = [c["id"] for c in video_track["clips"]]
    video_track["transitions"] = [{"kind": "fade", "after_clip_id": cid, "duration": 0.4} for cid in clip_ids[:-1]]
    if not video_track["clips"]:
        warnings.append("Nenhuma foto ou vídeo na biblioteca: o vídeo usa só fundo e textos. Envie arquivos e troque no editor.")

    # 3. Narration, music and captions.
    if narration_asset is not None:
        narration_track["clips"].append({"id": "narracao", "type": "audio", "asset_id": str(narration_asset.id), "start": 0, "duration": round(min(narration_length, total_length), 3)})
        used_assets.add(narration_asset.id)
    music_id = options.get("music_asset_id")
    music = owned.get(uuid.UUID(music_id)) if music_id else None
    if music is not None and music.kind == MediaKind.AUDIO:
        music_track["clips"].append({
            "id": "musica", "type": "audio", "asset_id": str(music.id), "start": 0,
            "duration": round(min(float(music.duration_seconds or total_length), total_length), 3),
            "volume": 0.25 if narration_asset is not None else 0.8,
        })
        used_assets.add(music.id)
    if options.get("captions"):
        report(0.6, "captions")
        y = 0.75
        clips: list[dict] = []
        if narration_asset is not None:
            try:
                words = ensure_transcript(session, narration_asset, language="pt")["words"]
                clips = caption_clips(words, 0, total_length, y=y)
            except TranscriptionUnavailable:
                warnings.append("Legendas com tempo aproximado: o modelo de transcrição não está disponível no servidor.")
        if not clips:
            clips = approximate_captions(scenes, starts, durations, y)
        captions_track["clips"] = clips

    report(0.9, "saving")
    document = ProjectDocument.model_validate(doc)
    title = (plan.get("title") or "Vídeo criado automaticamente").strip()[:255]
    project = Project(owner_id=owner_id, kind=ProjectKind.VIDEO, title=title)
    session.add(project)
    session.flush()
    revision = ProjectRevision(
        project_id=project.id, number=1, schema_version=SCHEMA_VERSION, document=document.model_dump(mode="json"),
        created_by=owner_id, message="Criado pelo criador automático",
    )
    session.add(revision)
    session.flush()
    project.current_revision_id = revision.id
    for asset_id in used_assets:
        session.add(ProjectAsset(project_id=project.id, asset_id=asset_id))
    session.add(OperationLog(
        user_id=owner_id, project_id=project.id, revision_id=revision.id, operation="project.created",
        details={"source": "creator", "plan_source": plan.get("source"), "scenes": len(scenes), "narration": narration_asset is not None},
    ))
    session.commit()
    result = {"project_id": str(project.id), "duration_seconds": total_length, "scenes": len(scenes)}
    if warnings:
        result["warnings"] = warnings
    return result
