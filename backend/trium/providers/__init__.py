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
from trium.providers.llm import InheritedLLM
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
    "InheritedLLM",
    "get_registry",
    "get_llm",
]


@lru_cache
def get_registry() -> ProviderRegistry:
    registry = ProviderRegistry()
    for provider in (ElevenLabsTTS(), KokoroTTS(), EdgeTTS(), InheritedLLM()):
        registry.register(provider)
    return registry


def get_llm() -> InheritedLLM:
    provider = get_registry().get("llm")
    assert isinstance(provider, InheritedLLM)
    return provider
