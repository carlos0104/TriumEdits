import json

import pytest

from test.trium.conftest import requires_db, requires_ffmpeg
from test.trium.test_media_api import upload
from test.trium.test_voice import fake_tts  # noqa: F401  (fixture)
from trium import automation
from trium.creator import Material, PlanError, ai_scenes, approximate_captions, match_materials, split_script
from trium.media.transcribe import TranscriptionUnavailable
from trium.providers import ProviderStatus, get_llm


def test_split_script_into_scenes():
    script = "Vem aí a feira de inverno. Dia 20, na praça central! Teremos música ao vivo, comidas típicas e brincadeiras para as crianças. Traga a família."
    scenes = split_script(script)
    assert len(scenes) >= 2
    assert " ".join(s["narration"] for s in scenes) == " ".join(script.split())
    assert all(2 <= s["seconds"] <= 15 for s in scenes)


def test_match_prefers_keywords_then_spreads():
    materials = [
        Material("a", "image", "logo da loja", [], None, 100, 100),
        Material("b", "video", "praça central", ["evento", "feira"], 20.0, 1920, 1080),
        Material("c", "image", "comidas", ["comida"], None, 100, 100),
    ]
    scenes = [
        {"narration": "Feira na praça", "keywords": ["praça"]},
        {"narration": "nada a ver", "keywords": []},
        {"narration": "outra", "keywords": [], "asset_id": "c"},
    ]
    match_materials(scenes, materials)
    assert scenes[0]["asset_id"] == "b"
    assert scenes[1]["asset_id"] == "a"  # first unused file
    assert scenes[2]["asset_id"] == "c"  # the model's valid pick is kept


def test_ai_scenes_parses_fenced_json_and_ignores_unknown_files():
    answer = "```json\n" + json.dumps({
        "title": "Feira de inverno",
        "scenes": [
            {"narration": "Vem aí a feira de inverno!", "headline": "Feira de inverno", "keywords": ["feira"], "file": 1},
            {"narration": "Traga a família.", "headline": "", "keywords": [], "file": 99},
            {"bad": True},
        ],
    }) + "\n```"
    materials = [Material("x", "image", "praça", [], None, 10, 10)]
    title, scenes = ai_scenes(lambda prompt: answer, "feira", 20, "9:16", materials)
    assert title == "Feira de inverno" and len(scenes) == 2
    assert scenes[0]["asset_id"] == "x" and "asset_id" not in scenes[1]
    with pytest.raises(PlanError):
        ai_scenes(lambda prompt: "não sei", "feira", 20, "9:16", materials)


def test_approximate_captions_cover_each_scene():
    clips = approximate_captions([{"narration": "um dois três quatro cinco seis"}], [2.0], [4.0], 0.75)
    assert [c["text"] for c in clips] == ["um dois três quatro", "cinco seis"]
    assert clips[0]["start"] == 2.0 and clips[1]["start"] == 4.0


@requires_db
def test_plan_needs_a_text_model_unless_there_is_a_script(member, api, monkeypatch):
    monkeypatch.setattr(type(get_llm()), "status", lambda self: ProviderStatus(False, "Nenhum modelo de texto configurado."))
    status = api.get("/api/v2/creator/status").json()
    assert status["llm_configured"] is False and "Gemini" in status["usage_terms"]
    assert api.post("/api/v2/creator/plan", json={"prompt": "vídeo da feira"}).status_code == 409
    assert api.post("/api/v2/creator/plan", json={}).status_code in (400, 422)
    plan = api.post("/api/v2/creator/plan", json={"prompt": "Feira de inverno", "script": "Vem aí a feira. Traga a família."})
    assert plan.status_code == 200, plan.text
    assert plan.json()["source"] == "script" and plan.json()["title"] == "Feira de inverno"


@requires_db
@requires_ffmpeg
def test_plan_with_text_model_and_build(member, api, monkeypatch, sample_video, sample_image, fake_tts):  # noqa: F811
    video = upload(api, sample_video, name="clipe.mp4").json()["asset"]
    image = upload(api, sample_image, name="logo.png").json()["asset"]
    assert api.patch(f"/api/v2/media/{video['id']}", json={"tags": ["praça", "feira"]}).status_code == 200
    llm = type(get_llm())
    monkeypatch.setattr(llm, "status", lambda self: ProviderStatus(True))
    answer = {"title": "Feira de inverno", "scenes": [
        {"narration": "Vem aí a feira de inverno na praça central.", "headline": "Feira de inverno", "keywords": ["praça"], "file": None},
        {"narration": "Traga a família e os amigos.", "headline": "[data do evento]", "keywords": ["logo"], "file": None},
    ]}
    monkeypatch.setattr(llm, "complete", lambda self, prompt, timeout=90: json.dumps(answer))
    plan = api.post("/api/v2/creator/plan", json={"prompt": "divulgar a feira", "seconds": 20}).json()
    assert plan["source"] == "ai"
    assert [s["asset_id"] for s in plan["scenes"]] == [video["id"], image["id"]]

    def unavailable(path, language=None):
        raise TranscriptionUnavailable("sem rede")

    monkeypatch.setattr(automation, "transcribe", unavailable)
    job = api.post("/api/v2/creator/build", json={
        "title": plan["title"], "aspect_ratio": "9:16", "source": "ai", "scenes": plan["scenes"],
        "voice": {"provider": "fake", "voice_id": "fake:ana"}, "captions": True,
    }).json()
    assert job["status"] == "succeeded", job
    result = job["result"]
    assert any("aproximado" in w for w in result["warnings"])
    project = api.get(f"/api/v2/projects/{result['project_id']}").json()
    tracks = {t["id"]: t for t in project["document"]["tracks"]}
    assert [c["asset_id"] for c in tracks["video-1"]["clips"]] == [video["id"], image["id"]]
    assert tracks["video-1"]["transitions"][0]["kind"] == "fade"
    assert [c["text"] for c in tracks["text-1"]["clips"]] == ["Feira de inverno", "[data do evento]"]
    assert tracks["audio-1"]["clips"][0]["type"] == "audio"  # narration
    assert tracks["captions-1"]["clips"]
    # Narration (1.5 s fake voice) sets the pace.
    assert project["duration_seconds"] == pytest.approx(1.5, abs=0.1)
    # The project is a normal, exportable video.
    export = api.post(f"/api/v2/projects/{result['project_id']}/exports", json={"quality": "leve"})
    assert export.status_code == 201 and export.json()["job"]["status"] == "succeeded", export.text


@requires_db
@requires_ffmpeg
def test_build_without_voice_or_files(member, api, fake_tts):  # noqa: F811
    fake_tts.fail = True
    job = api.post("/api/v2/creator/build", json={
        "title": "Só texto", "scenes": [{"narration": "Olá a todos", "headline": "Olá", "seconds": 3}],
        "voice": {"provider": "fake", "voice_id": "fake:ana"}, "captions": True,
    }).json()
    assert job["status"] == "succeeded", job
    warnings = " ".join(job["result"]["warnings"])
    assert "narração não foi gerada" in warnings and "Nenhuma foto" in warnings
    project = api.get(f"/api/v2/projects/{job['result']['project_id']}").json()
    assert project["duration_seconds"] == 3


@requires_db
def test_plan_and_remake_run_in_the_background(member, api):
    job = api.post("/api/v2/creator/plan/start", json={"prompt": "Feira", "script": "Vem aí a feira. Traga a família."})
    assert job.status_code == 202, job.text
    job = api.get(f"/api/v2/jobs/{job.json()['id']}").json()
    assert job["kind"] == "creator.plan" and job["status"] == "succeeded", job
    assert job["result"]["plan"]["source"] == "script" and job["result"]["plan"]["title"] == "Feira"
    missing = api.post("/api/v2/creator/remake/start", json={"asset_id": "00000000-0000-0000-0000-000000000001"})
    assert missing.status_code in (404, 409)
