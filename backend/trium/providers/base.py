"""AI Provider Manager: one adapter per provider, chosen by configuration.

Features ask the registry for "a configured provider with capability X" instead
of importing a vendor SDK, so a provider can be replaced (ElevenLabs -> Kokoro)
without touching the features that use it.
"""

from __future__ import annotations

import abc
import enum
from dataclasses import dataclass


class Capability(str, enum.Enum):
    TTS = "tts"
    TRANSCRIPTION = "transcription"
    SCENE_DETECTION = "scene_detection"
    LLM = "llm"
    IMAGE_GENERATION = "image_generation"
    BACKGROUND_REMOVAL = "background_removal"
    MUSIC = "music"


class Runtime(str, enum.Enum):
    LOCAL = "local"  # runs on our own CPU/GPU
    API = "api"  # external paid or free-tier service


@dataclass(frozen=True)
class ProviderInfo:
    name: str
    display_name: str
    capabilities: frozenset[Capability]
    runtime: Runtime
    license: str
    requires_gpu: bool = False
    # Shown to users so nobody publishes content their plan does not allow.
    usage_terms: str = ""


@dataclass(frozen=True)
class ProviderStatus:
    configured: bool
    reason: str = ""


class ProviderError(RuntimeError):
    def __init__(self, provider: str, message: str, *, retryable: bool = False):
        super().__init__(f"{provider}: {message}")
        self.provider = provider
        self.retryable = retryable


class ProviderNotConfigured(ProviderError):
    def __init__(self, provider: str, reason: str):
        super().__init__(provider, reason, retryable=False)


class Provider(abc.ABC):
    info: ProviderInfo

    @abc.abstractmethod
    def status(self) -> ProviderStatus:
        """Whether the provider can be used now. Must not spend credits."""

    def require_configured(self) -> None:
        status = self.status()
        if not status.configured:
            raise ProviderNotConfigured(self.info.name, status.reason)


class ProviderRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, Provider] = {}

    def register(self, provider: Provider) -> None:
        name = provider.info.name
        if name in self._providers:
            raise ValueError(f"provider {name!r} already registered")
        self._providers[name] = provider

    def get(self, name: str) -> Provider:
        try:
            return self._providers[name]
        except KeyError:
            raise LookupError(f"unknown provider {name!r}") from None

    def all(self) -> list[Provider]:
        return list(self._providers.values())

    def for_capability(self, capability: Capability, *, configured_only: bool = True) -> list[Provider]:
        found = [p for p in self._providers.values() if capability in p.info.capabilities]
        if configured_only:
            found = [p for p in found if p.status().configured]
        return found
