"""Remake a finished video: understand it (speech + frames), then plan a better version.

The plan has the same shape as the automatic creator's, so the person reviews it on
the same screen and the same builder turns it into an editable project. Scenes can
reuse moments of the original video (``asset_id`` = the original, ``source_in`` =
where in it to start).
"""

from __future__ import annotations

import subprocess
import tempfile
import uuid
from pathlib import Path

from loguru import logger
from sqlalchemy.orm import Session

from trium.automation import asset_path, ensure_analysis, ensure_transcript
from trium.creator import MAX_SCENES, Material, PlanError, _estimate_seconds, _parse_json, list_materials
from trium.db.models import MediaAsset, MediaKind, MediaStatus
from trium.media.transcribe import TranscriptionUnavailable

MAX_FRAMES = 10

PROMPT = """Você é editor de vídeos curtos para redes sociais no Brasil.
A pessoa enviou um vídeo pronto e quer uma versão NOVA e MELHOR dele, no formato {aspect}, com cerca de {seconds} segundos.

O que se fala no vídeo original (transcrição automática, pode ter erros):
{transcript}

Quadros do vídeo original (as imagens anexadas, na ordem), com o momento de cada um:
{frames}

Trechos do vídeo original que podem ser reaproveitados (início em segundos):
{moments}

Outros arquivos da biblioteca da pessoa (use o número; não invente arquivos):
{catalog}
{wishes}
Faça assim:
1. Entenda a mensagem, o público, o produto/marca e o tom do original.
2. Escreva um roteiro melhor: gancho forte nos 2 primeiros segundos, frases curtas, ritmo de Reels,
   uma ideia por cena e chamada para ação no fim. Mantenha os fatos do original; não invente preços,
   datas, nomes ou números que não aparecem nele (use [colchetes] para a pessoa completar).
3. Para cada cena, escolha o visual: um trecho do original ("original": segundo de início) ou um arquivo
   da biblioteca ("file": número), ou nenhum.

Responda SOMENTE com JSON válido neste formato:
{{"title": "nome curto do projeto",
  "notes": "2 ou 3 frases dizendo o que o original comunica e o que a nova versão melhora",
  "scenes": [{{"narration": "frase falada (8 a 20 palavras)", "headline": "texto curto na tela (até 6 palavras) ou vazio",
               "keywords": ["palavras"], "original": segundo ou null, "file": número ou null}}]}}
Use de {min_scenes} a {max_scenes} cenas."""


def _frame_times(duration: float, cuts: list[float]) -> list[float]:
    """One frame shortly after each cut, filled up with evenly spaced ones."""
    times = [min(duration - 0.1, c + 0.4) for c in cuts if 0 < c < duration - 0.5]
    step = duration / (MAX_FRAMES + 1)
    times += [step * (i + 1) for i in range(MAX_FRAMES)]
    chosen: list[float] = []
    for t in sorted(times):
        if all(abs(t - c) >= max(1.0, duration / 25) for c in chosen):
            chosen.append(round(max(0.0, t), 2))
    if len(chosen) > MAX_FRAMES:  # keep an even spread
        chosen = [chosen[round(i * (len(chosen) - 1) / (MAX_FRAMES - 1))] for i in range(MAX_FRAMES)]
    return chosen


def extract_frames(path: Path, times: list[float], *, ffmpeg: str = "ffmpeg") -> list[bytes]:
    frames = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, t in enumerate(times):
            out = Path(tmp) / f"f{i}.jpg"
            subprocess.run(
                [ffmpeg, "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1",
                 "-vf", "scale='min(512,iw)':-2", "-q:v", "4", str(out)],
                check=False, timeout=60, capture_output=True,
            )
            if out.exists() and out.stat().st_size:
                frames.append(out.read_bytes())
    return frames


def transcript_lines(words: list[dict], per_line: int = 12) -> str:
    """Words grouped in short lines with the time each starts, so the model knows where things are said."""
    lines = []
    for i in range(0, len(words), per_line):
        chunk = words[i : i + per_line]
        lines.append(f"[{chunk[0]['start']:.1f} s] " + " ".join(w["text"] for w in chunk))
    return "\n".join(lines).strip()


def _moments(duration: float, cuts: list[float]) -> list[tuple[float, float]]:
    bounds = [0.0] + [c for c in cuts if 0.5 < c < duration - 0.5] + [duration]
    spans = [(round(a, 2), round(b, 2)) for a, b in zip(bounds, bounds[1:]) if b - a >= 0.8]
    if len(spans) < 3:  # few cuts: offer even slices instead
        n = max(3, min(12, int(duration // 4)))
        spans = [(round(duration * i / n, 2), round(duration * (i + 1) / n, 2)) for i in range(n)]
    return spans[:30]


def remake_plan(session: Session, owner_id: uuid.UUID, *, asset_id: uuid.UUID, seconds: int, aspect_ratio: str,
                wishes: str, complete, sees_images: bool = True) -> dict:
    """``complete(prompt, images)`` must return the model's text answer."""
    original = session.get(MediaAsset, asset_id)
    if original is None or original.owner_id != owner_id or original.deleted_at is not None:
        raise LookupError("vídeo não encontrado")
    if original.kind != MediaKind.VIDEO or original.status != MediaStatus.READY:
        raise PlanError("escolha um vídeo que já terminou de carregar")
    duration = float(original.duration_seconds or 0)
    path = asset_path(session, original)

    cuts: list[float] = []
    try:
        cuts = list(ensure_analysis(session, original).get("scenes") or [])
    except Exception as exc:  # analysis is a help, not a requirement
        logger.warning(f"remake: analysis failed: {exc}")
    transcript_text = ""
    if original.has_audio:
        try:
            transcript_text = transcript_lines(ensure_transcript(session, original).get("words") or [])
        except TranscriptionUnavailable as exc:
            logger.warning(f"remake: no transcript: {exc}")
    times = _frame_times(duration, cuts) if duration else [0.0]
    images = extract_frames(path, times) if sees_images else []
    moments = _moments(duration, cuts) if duration else []

    materials = [m for m in list_materials(session, owner_id) if m.id != str(original.id)]
    catalog = "\n".join(f"{i + 1}. {m.kind} “{m.title}”" for i, m in enumerate(materials[:40])) or "(nenhum)"
    n = max(2, round(seconds / 5))
    prompt = PROMPT.format(
        aspect=aspect_ratio, seconds=seconds,
        transcript=transcript_text[:6000] or "(sem fala ou transcrição indisponível)",
        frames="\n".join(f"imagem {i + 1}: {t:.1f} s" for i, t in enumerate(times[: len(images)])) or "(o modelo configurado não recebe imagens; use a transcrição)",
        moments="\n".join(f"- {a:.1f} s a {b:.1f} s" for a, b in moments) or "(nenhum)",
        catalog=catalog,
        wishes=f"\nO que a pessoa quer na nova versão: {wishes.strip()[:1000]}\n" if wishes.strip() else "",
        min_scenes=max(2, n - 1), max_scenes=min(MAX_SCENES, n + 2),
    )

    data, raw = None, None
    for attempt in range(2):
        answer = complete(prompt, images)
        try:
            data = _parse_json(answer)
            raw = data.get("scenes")
            if not isinstance(raw, list) or not raw:
                raise PlanError("o roteiro veio sem cenas")
            break
        except PlanError as exc:
            logger.warning(f"remake: resposta inutilizável (tentativa {attempt + 1}): {exc}; início: {str(answer)[:300]!r}")
            if attempt:
                raise
            prompt += "\n\nATENÇÃO: responda apenas com o objeto JSON pedido, completo e válido."

    scenes = []
    for item in raw[:MAX_SCENES]:
        if not isinstance(item, dict):
            continue
        narration = str(item.get("narration") or "").strip()[:600]
        headline = str(item.get("headline") or "").strip()[:80]
        if not narration and not headline:
            continue
        scene = {
            "narration": narration, "headline": headline,
            "keywords": [str(k)[:40] for k in item.get("keywords") or [] if str(k).strip()][:8],
            "seconds": _estimate_seconds(narration or headline),
        }
        start = item.get("original")
        number = item.get("file")
        if isinstance(start, (int, float)) and 0 <= start < duration:
            scene["asset_id"] = str(original.id)
            scene["source_in"] = round(float(start), 2)
        elif isinstance(number, int) and 1 <= number <= min(40, len(materials)):
            scene["asset_id"] = materials[number - 1].id
        else:  # no pick: use the original at an even spot, so the new video keeps its look
            scene["asset_id"] = str(original.id)
            scene["source_in"] = round(moments[len(scenes) % len(moments)][0], 2) if moments else 0.0
        scenes.append(scene)
    if not scenes:
        raise PlanError("o roteiro veio sem cenas")

    original_material = Material(
        id=str(original.id), kind="video", title=original.title, tags=sorted(t.name for t in original.tags),
        duration=duration or None, width=original.width, height=original.height,
    )
    return {
        "title": str(data.get("title") or f"Nova versão de {original.title}").strip()[:120],
        "notes": str(data.get("notes") or "").strip()[:800],
        "aspect_ratio": aspect_ratio,
        "source": "ai",
        "scenes": scenes,
        "materials": [original_material.__dict__] + [m.__dict__ for m in materials],
        "understood": {"transcript": bool(transcript_text), "frames": len(images)},
    }
