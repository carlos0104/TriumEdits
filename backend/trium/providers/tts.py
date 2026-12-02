"""Text-to-speech adapters.

They wrap the engines that already exist and are tested in
``app.services.voice`` (MoneyPrinterTurbo) instead of re-implementing them.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass
from pathlib import Path

from trium.providers.base import (
    Capability,
    Provider,
    ProviderError,
    ProviderInfo,
    ProviderStatus,
    Runtime,
)


@dataclass(frozen=True)
class Voice:
    id: str  # provider-qualified id understood by app.services.voice.tts
    name: str
    language: str | None = None


@dataclass(frozen=True)
class SpeechResult:
    path: Path
    characters: int


class TTSProvider(Provider, abc.ABC):
    @abc.abstractmethod
    def list_voices(self) -> list[Voice]: ...

    def synthesize(
        self, text: str, voice: Voice, output_path: str | Path, *, rate: float = 1.0, volume: float = 1.0
    ) -> SpeechResult:
        self.require_configured()
        from app.services import voice as voice_service

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        sub_maker = voice_service.tts(text, voice.id, rate, str(output_path), volume)
        if sub_maker is None or not output_path.is_file() or output_path.stat().st_size == 0:
            raise ProviderError(self.info.name, "speech synthesis failed", retryable=True)
        return SpeechResult(path=output_path, characters=len(text))


class ElevenLabsTTS(TTSProvider):
    info = ProviderInfo(
        name="elevenlabs",
        display_name="ElevenLabs",
        capabilities=frozenset({Capability.TTS}),
        runtime=Runtime.API,
        license="Serviço comercial",
        usage_terms=(
            "Plano Free: 10 mil créditos/mês, sem uso comercial e com atribuição obrigatória. "
            "Planos pagos incluem licença comercial."
        ),
    )

    def _api_key(self) -> str:
        from app.services import voice as voice_service

        return voice_service.get_elevenlabs_api_key()

    def status(self) -> ProviderStatus:
        if not self._api_key():
            return ProviderStatus(False, "Defina ELEVENLABS_API_KEY no servidor.")
        return ProviderStatus(True)

    def list_voices(self) -> list[Voice]:
        self.require_configured()
        from app.services import voice as voice_service

        voices = []
        # Format: elevenlabs:{voice_id}:{name} (only voices marked as favourite).
        for qualified in voice_service.get_elevenlabs_voices(self._api_key()):
            _, _, name = qualified.split(":", 2)
            voices.append(Voice(id=qualified, name=name))
        return voices


class KokoroTTS(TTSProvider):
    info = ProviderInfo(
        name="kokoro",
        display_name="Kokoro (local)",
        capabilities=frozenset({Capability.TTS}),
        runtime=Runtime.LOCAL,
        license="Apache-2.0",
        usage_terms="Código e pesos Apache 2.0: uso comercial permitido.",
    )

    def status(self) -> ProviderStatus:
        from app.config import config

        if not (config.kokoro.get("base_url", "") or "").strip():
            return ProviderStatus(False, "Configure o servidor Kokoro ([kokoro] base_url).")
        return ProviderStatus(True)

    def list_voices(self) -> list[Voice]:
        self.require_configured()
        from app.services import voice as voice_service

        return [
            Voice(id=v, name=v.removeprefix("kokoro:"), language=_kokoro_language(v))
            for v in voice_service.get_kokoro_voices(fallback=False)
        ]


def _kokoro_language(qualified: str) -> str | None:
    # Kokoro voice ids start with a language letter: p = Portuguese, a/b = English…
    prefix = qualified.removeprefix("kokoro:")[:1]
    return {"p": "pt-BR", "a": "en-US", "b": "en-GB", "e": "es", "f": "fr"}.get(prefix)


class EdgeTTS(TTSProvider):
    info = ProviderInfo(
        name="edge",
        display_name="Microsoft Edge TTS",
        capabilities=frozenset({Capability.TTS}),
        runtime=Runtime.API,
        license="Serviço não oficial",
        usage_terms="Gratuito, sem contrato nem garantia de continuidade; termos comerciais não definidos.",
    )

    def status(self) -> ProviderStatus:
        return ProviderStatus(True)

    def list_voices(self) -> list[Voice]:
        from app.services import voice as voice_service

        return [
            Voice(id=v, name=v, language=v[:5])
            for v in voice_service.get_all_azure_voices(filter_locals=["pt-BR", "pt-PT", "en-US", "es-"])
        ]
