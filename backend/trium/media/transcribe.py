"""Word-level transcription with faster-whisper (MIT), on CPU.

The model is downloaded from Hugging Face on first use into
``TRIUM_MODELS_DIR`` (``small`` ≈ 480 MB) and runs offline afterwards.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from trium.settings import get_settings


class TranscriptionUnavailable(RuntimeError):
    pass


@lru_cache(maxsize=1)
def _model(name: str, models_dir: str):
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:  # pragma: no cover - dependency is installed with the backend
        raise TranscriptionUnavailable("faster-whisper não está instalado") from exc
    try:
        return WhisperModel(name, device="cpu", compute_type="int8", download_root=models_dir)
    except Exception as exc:  # network blocked, disk full, corrupt download…
        raise TranscriptionUnavailable(f"não foi possível carregar o modelo {name}: {type(exc).__name__}") from exc


def transcribe(path: Path, *, language: str | None = None) -> dict:
    settings = get_settings()
    settings.models_dir.mkdir(parents=True, exist_ok=True)
    model = _model(settings.whisper_model, str(settings.models_dir))
    segments, info = model.transcribe(
        str(path), language=language, word_timestamps=True, vad_filter=True, beam_size=1
    )
    words = []
    for segment in segments:
        for word in segment.words or []:
            words.append({"start": round(word.start, 3), "end": round(word.end, 3), "text": word.word.strip()})
    return {"language": info.language, "model": settings.whisper_model, "words": words}
