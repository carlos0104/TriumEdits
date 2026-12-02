"""ElevenLabs voices list all account voices (not only favourites) and fall back clearly."""

import pytest

from trium.providers import ProviderError
from trium.providers import elevenlabs_account as account
from trium.providers.tts import ElevenLabsTTS


class FakeResponse:
    def __init__(self, status, data):
        self.status_code = status
        self._data = data

    def json(self):
        return self._data

    def close(self):
        pass


@pytest.fixture
def calls(monkeypatch):
    seen = []

    def install(responses):
        def fake_get(url, params=None, headers=None, timeout=None, allow_redirects=True):
            assert allow_redirects is False and headers == {"xi-api-key": "k"}
            seen.append((url, dict(params or {})))
            return responses.pop(0)

        monkeypatch.setattr(account.requests, "get", fake_get)
        return seen

    account._plan_cache.clear()
    return install


def test_lists_every_voice_with_portuguese_first(calls):
    seen = calls([
        FakeResponse(200, {"voices": [
            {"voice_id": "a", "name": "Sarah", "labels": {"language": "en"}},
            {"voice_id": "b", "name": "Juliana", "labels": {"language": "pt", "accent": "brazilian"}},
        ], "has_more": True, "next_page_token": "t"}),
        FakeResponse(200, {"voices": [{"voice_id": "c", "name": "Off", "status": "disabled"}], "has_more": False}),
    ])
    catalog = account.list_voices("k")
    assert [(v[0], v[2]) for v in catalog.voices] == [("b", "pt-BR"), ("a", "en")]
    assert catalog.note == ""
    assert "is_favorite" not in seen[0][1] and seen[1][1]["next_page_token"] == "t"


def test_missing_permission_falls_back_to_premade_voices(calls):
    calls([FakeResponse(401, {"detail": {"status": "missing_permissions", "message": "missing voices_read"}})])
    catalog = account.list_voices("k")
    assert len(catalog.voices) == len(account.PREMADE_VOICES)
    assert "Voices: Read" in catalog.note


def test_rejected_key_is_an_error_not_an_empty_list(calls, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "k")
    calls([FakeResponse(401, {"detail": {"status": "invalid_api_key", "message": "Invalid API key"}})])
    with pytest.raises(ProviderError, match="recusou a chave"):
        ElevenLabsTTS().voice_catalog()


def test_plan_summary_reads_the_real_tier(calls):
    calls([FakeResponse(200, {"tier": "starter", "character_count": 1234, "character_limit": 30000,
                              "next_character_count_reset_unix": 1767571200})])
    text = account.plan_summary("k")
    assert "Starter" in text and "1.234 de 30.000" in text and "renova em 05/01" in text
    assert account.plan_summary("k") == text  # cached, no second call
