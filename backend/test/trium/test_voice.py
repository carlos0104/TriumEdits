import subprocess
from pathlib import Path

import pytest

from test.trium.conftest import requires_db, requires_ffmpeg
from trium.providers import Capability, ProviderError, ProviderInfo, ProviderStatus, Runtime, TTSProvider, Voice, get_registry
from trium.providers.tts import SpeechResult


class FakeTTS(TTSProvider):
    info = ProviderInfo(name="fake", display_name="Voz de teste", capabilities=frozenset({Capability.TTS}),
                        runtime=Runtime.LOCAL, license="MIT", usage_terms="Só para testes.")
    fail = False

    def status(self):
        return ProviderStatus(True)

    def list_voices(self):
        return [Voice(id="fake:ana", name="Ana", language="pt-BR")]

    def synthesize(self, text, voice, output_path, *, rate=1.0, volume=1.0):
        if self.fail:
            raise ProviderError("fake", "quota exceeded")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=200:d=1.5", str(output_path)], check=True)
        return SpeechResult(path=Path(output_path), characters=len(text))


@pytest.fixture
def fake_tts():
    registry = get_registry()
    provider = FakeTTS()
    registry._providers["fake"] = provider
    yield provider
    registry._providers.pop("fake", None)


@requires_db
@requires_ffmpeg
def test_voice_generation_goes_to_library_and_counts_usage(member, api, fake_tts, monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    providers = {p["name"]: p for p in api.get("/api/v2/voice/providers").json()}
    assert providers["fake"]["configured"] is True
    assert api.get("/api/v2/voice/providers/fake/voices").json() == [{"id": "fake:ana", "name": "Ana", "language": "pt-BR"}]

    gen = api.post("/api/v2/voice/generations", json={"provider": "fake", "voice_id": "fake:ana", "voice_name": "Ana", "text": "Olá, equipe!"}).json()
    assert gen["job"]["status"] == "succeeded", gen
    assert gen["asset"]["kind"] == "audio" and gen["asset"]["source"] == "narration"
    assert gen["asset"]["duration_seconds"] == pytest.approx(1.5, abs=0.1)
    assert api.get("/api/v2/voice/providers").json()[-1]["characters_this_month"] == len("Olá, equipe!")
    assert api.get("/api/v2/voice/generations").json()[0]["id"] == gen["id"]


@requires_db
def test_voice_provider_errors(member, api, fake_tts):
    fake_tts.fail = True
    gen = api.post("/api/v2/voice/generations", json={"provider": "fake", "voice_id": "fake:ana", "text": "Oi"}).json()
    assert gen["job"]["status"] == "failed" and "provedor" in gen["job"]["error_message"].lower()
    assert api.post("/api/v2/voice/generations", json={"provider": "nada", "voice_id": "x", "text": "Oi"}).status_code == 404
    assert api.post("/api/v2/voice/generations", json={"provider": "fake", "voice_id": "x", "text": ""}).status_code in (400, 422)  # upstream maps validation errors to 400


@requires_db
def test_unconfigured_elevenlabs_is_refused(member, api, monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    from app.config import config

    monkeypatch.setitem(config.app, "elevenlabs_api_key", "")
    eleven = next(p for p in api.get("/api/v2/voice/providers").json() if p["name"] == "elevenlabs")
    if eleven["configured"]:
        pytest.skip("ElevenLabs key configured in this environment")
    response = api.post("/api/v2/voice/generations", json={"provider": "elevenlabs", "voice_id": "x", "text": "Oi"})
    assert response.status_code == 409
