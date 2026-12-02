import pytest

from trium.providers import (
    Capability,
    ProviderNotConfigured,
    ProviderRegistry,
    Voice,
    get_registry,
)
from trium.providers.tts import ElevenLabsTTS, KokoroTTS


@pytest.fixture
def no_elevenlabs_key(monkeypatch):
    from app.config import config

    monkeypatch.setitem(config.elevenlabs, "api_key", "")
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)


def test_registry_lists_tts_providers():
    names = {p.info.name for p in get_registry().for_capability(Capability.TTS, configured_only=False)}
    assert {"elevenlabs", "kokoro", "edge"} <= names


def test_duplicate_registration_is_rejected():
    registry = ProviderRegistry()
    registry.register(KokoroTTS())
    with pytest.raises(ValueError):
        registry.register(KokoroTTS())


def test_elevenlabs_without_key_is_not_configured_and_spends_nothing(no_elevenlabs_key, monkeypatch, tmp_path):
    called = []
    monkeypatch.setattr("app.services.voice.tts", lambda *a, **k: called.append(a))
    provider = ElevenLabsTTS()

    assert not provider.status().configured
    with pytest.raises(ProviderNotConfigured):
        provider.synthesize("Olá", Voice(id="elevenlabs:abc:Ana", name="Ana"), tmp_path / "out.mp3")
    assert called == []


def test_elevenlabs_reads_key_from_environment(no_elevenlabs_key, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-key")
    assert ElevenLabsTTS().status().configured


def test_synthesize_delegates_to_existing_engine(monkeypatch, tmp_path):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-key")
    calls = []

    def fake_tts(text, voice_name, rate, voice_file, volume):
        calls.append((text, voice_name, rate, volume))
        with open(voice_file, "wb") as fh:
            fh.write(b"ID3fake-mp3")
        return object()

    monkeypatch.setattr("app.services.voice.tts", fake_tts)
    result = ElevenLabsTTS().synthesize(
        "Bem-vindos ao evento", Voice(id="elevenlabs:abc:Ana", name="Ana"), tmp_path / "n" / "out.mp3", rate=1.1
    )
    assert calls == [("Bem-vindos ao evento", "elevenlabs:abc:Ana", 1.1, 1.0)]
    assert result.path.read_bytes() == b"ID3fake-mp3"
    assert result.characters == len("Bem-vindos ao evento")


def test_failed_synthesis_raises_retryable_error(monkeypatch, tmp_path):
    from trium.providers import ProviderError

    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-key")
    monkeypatch.setattr("app.services.voice.tts", lambda *a, **k: None)
    with pytest.raises(ProviderError) as info:
        ElevenLabsTTS().synthesize("x", Voice(id="elevenlabs:a:b", name="b"), tmp_path / "o.mp3")
    assert info.value.retryable
