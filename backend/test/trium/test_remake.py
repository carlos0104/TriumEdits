import json

import pytest

from test.trium.conftest import requires_db, requires_ffmpeg
from test.trium.test_media_api import upload
from trium import automation
from trium.media.transcribe import TranscriptionUnavailable
from trium.providers import ProviderStatus, get_llm
from trium.remake import _frame_times, _moments, transcript_lines


def test_frame_times_spread_and_follow_cuts():
    times = _frame_times(30.0, [5.0, 12.0])
    assert 3 <= len(times) <= 10 and times == sorted(times)
    assert any(abs(t - 5.4) < 0.01 for t in times)
    assert all(0 <= t < 30 for t in times)


def test_moments_and_transcript_lines():
    assert len(_moments(20.0, [])) >= 3
    assert _moments(20.0, [6.0, 13.0]) == [(0.0, 6.0), (6.0, 13.0), (13.0, 20.0)]
    words = [{"start": i * 0.5, "end": i * 0.5 + 0.4, "text": f"p{i}"} for i in range(14)]
    assert transcript_lines(words).splitlines()[1].startswith("[6.0 s] p12")


@requires_db
@requires_ffmpeg
def test_remake_plans_a_new_version_using_moments_of_the_original(member, api, monkeypatch, sample_video):
    video = upload(api, sample_video, name="reels-pronto.mp4").json()["asset"]
    llm = type(get_llm())
    monkeypatch.setattr(llm, "status", lambda self: ProviderStatus(True))
    monkeypatch.setattr(llm, "sees_images", lambda self: True)
    seen = {}

    def answer(self, prompt, *, timeout=120, images=None):
        seen["images"] = len(images or [])
        seen["prompt"] = prompt
        return json.dumps({"title": "CRM em 20 segundos", "notes": "O original explica o CRM; a nova versão abre com um gancho.",
                           "scenes": [{"narration": "Você ainda perde clientes no caderno?", "headline": "Chega de caderno", "original": 0.5},
                                      {"narration": "Com o CRM tudo fica num só lugar.", "headline": "", "original": None, "file": None}]})

    monkeypatch.setattr(llm, "complete_json", answer)

    def unavailable(path, language=None):
        raise TranscriptionUnavailable("sem rede")

    monkeypatch.setattr(automation, "transcribe", unavailable)
    response = api.post("/api/v2/creator/remake", json={"asset_id": video["id"], "seconds": 20, "wishes": "mais dinâmico"})
    assert response.status_code == 200, response.text
    plan = response.json()
    assert plan["title"] == "CRM em 20 segundos" and "gancho" in plan["notes"]
    assert seen["images"] >= 1 and "mais dinâmico" in seen["prompt"]
    assert [s["asset_id"] for s in plan["scenes"]] == [video["id"], video["id"]]
    assert plan["scenes"][0]["source_in"] == pytest.approx(0.5)
    assert plan["materials"][0]["id"] == video["id"]

    job = api.post("/api/v2/creator/build", json={
        "title": plan["title"], "aspect_ratio": "9:16", "source": "ai", "scenes": plan["scenes"], "captions": True,
    }).json()
    assert job["status"] == "succeeded", job
    project = api.get(f"/api/v2/projects/{job['result']['project_id']}").json()
    clips = {t["id"]: t for t in project["document"]["tracks"]}["video-1"]["clips"]
    assert clips[0]["asset_id"] == video["id"] and clips[0]["source_in"] == pytest.approx(0.5)


@requires_db
def test_remake_needs_own_ready_video(member, api, monkeypatch):
    llm = type(get_llm())
    monkeypatch.setattr(llm, "status", lambda self: ProviderStatus(True))
    response = api.post("/api/v2/creator/remake", json={"asset_id": "00000000-0000-0000-0000-000000000000"})
    assert response.status_code == 404
