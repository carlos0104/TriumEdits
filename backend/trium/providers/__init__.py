from functools import lru_cache

from trium.providers.base import (
    Capability,
    Provider,
    ProviderError,
    ProviderInfo,
    ProviderNotConfigured,
    ProviderRegistry,
    ProviderStatus,
    Runtime,
)
from trium.providers.tts import EdgeTTS, ElevenLabsTTS, KokoroTTS, TTSProvider, Voice

__all__ = [
    "Capability",
    "Provider",
    "ProviderError",
    "ProviderInfo",
    "ProviderNotConfigured",
    "ProviderRegistry",
    "ProviderStatus",
    "Runtime",
    "TTSProvider",
    "Voice",
    "get_registry",
]


@lru_cache
def get_registry() -> ProviderRegistry:
    registry = ProviderRegistry()
    for provider in (ElevenLabsTTS(), KokoroTTS(), EdgeTTS()):
        registry.register(provider)
    return registry
