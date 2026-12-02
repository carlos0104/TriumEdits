"""The creator copes with text models that answer slightly off-format (no database needed)."""

import json
import types

import pytest

from trium import creator
from trium.providers import llm as llm_module

GOOD = {"title": "CRM", "scenes": [{"narration": "Organize seus clientes num só lugar.", "headline": "CRM", "keywords": [], "file": None}]}


def test_parse_json_forgives_fences_and_trailing_commas():
    text = '```json\n{"title": "CRM", "scenes": [{"narration": "Oi.",},],}\n```'
    assert creator._parse_json(text)["scenes"][0]["narration"] == "Oi."
    with pytest.raises(creator.PlanError):
        creator._parse_json("Claro! Aqui vai o roteiro sem JSON.")


def test_ai_scenes_retries_once_after_an_unusable_answer():
    answers = iter(["Desculpe, não consegui.", json.dumps(GOOD)])
    prompts = []

    def complete(prompt):
        prompts.append(prompt)
        return next(answers)

    title, scenes = creator.ai_scenes(complete, "Crm Para Empresas", 30, "9:16", [])
    assert title == "CRM" and scenes[0]["narration"].startswith("Organize")
    assert len(prompts) == 2 and "apenas com o objeto JSON" in prompts[1]


def test_ai_scenes_gives_up_after_two_bad_answers():
    with pytest.raises(creator.PlanError):
        creator.ai_scenes(lambda prompt: "nada", "x", 30, "9:16", [])


def test_gemini_is_asked_for_json(monkeypatch):
    seen = {}

    class FakeModels:
        def generate_content(self, model, contents, config):
            seen.update(model=model, mime=config.response_mime_type, tokens=config.max_output_tokens, contents=contents)
            return types.SimpleNamespace(text=json.dumps(GOOD), candidates=[types.SimpleNamespace(finish_reason="STOP")], prompt_feedback=None)

    class FakeClient:
        def __init__(self, api_key):
            seen["key_given"] = bool(api_key)
            self.models = FakeModels()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    from google import genai

    monkeypatch.setattr(genai, "Client", FakeClient)
    monkeypatch.setenv("TRIUM_LLM_PROVIDER", "gemini")
    monkeypatch.setenv("TRIUM_LLM_API_KEY", "chave-de-teste")
    answer = llm_module.InheritedLLM().complete_json("roteiro")
    assert json.loads(answer)["title"] == "CRM"
    assert seen["mime"] == "application/json" and seen["tokens"] >= 8192 and seen["key_given"]
    llm_module.InheritedLLM().complete_json("roteiro", images=[b"\xff\xd8jpeg"])
    assert len(seen["contents"]) == 2 and seen["contents"][-1] == "roteiro"  # picture first, then the text


def test_gemini_blocked_answer_is_a_provider_error(monkeypatch):
    class FakeClient:
        def __init__(self, api_key):
            self.models = types.SimpleNamespace(generate_content=lambda **kw: types.SimpleNamespace(
                text=None, candidates=[], prompt_feedback=types.SimpleNamespace(block_reason="SAFETY")))

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    from google import genai

    monkeypatch.setattr(genai, "Client", FakeClient)
    monkeypatch.setenv("TRIUM_LLM_PROVIDER", "gemini")
    monkeypatch.setenv("TRIUM_LLM_API_KEY", "chave-de-teste")
    with pytest.raises(llm_module.ProviderError, match="SAFETY"):
        llm_module.InheritedLLM().complete_json("roteiro")


def test_gemini_falls_back_to_a_free_model(monkeypatch):
    tried = []

    class FakeModels:
        def generate_content(self, model, contents, config):
            tried.append(model)
            if len(tried) == 1:
                raise RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded for this model")
            return types.SimpleNamespace(text=json.dumps(GOOD), candidates=[], prompt_feedback=None)

    class FakeClient:
        def __init__(self, api_key):
            self.models = FakeModels()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    from google import genai

    monkeypatch.setattr(genai, "Client", FakeClient)
    monkeypatch.setattr(llm_module, "_working_model", {})
    monkeypatch.setenv("TRIUM_LLM_PROVIDER", "gemini")
    monkeypatch.setenv("TRIUM_LLM_API_KEY", "chave-de-teste")
    monkeypatch.setenv("TRIUM_LLM_MODEL", "gemini-pro-sem-cota")
    assert json.loads(llm_module.InheritedLLM().complete_json("roteiro"))["title"] == "CRM"
    assert tried[0] == "gemini-pro-sem-cota" and tried[1] in llm_module.GEMINI_FREE_MODELS
    assert llm_module._working_model["gemini"] == tried[1]


def test_provider_errors_are_explained():
    explain = llm_module.explain_provider_error
    assert "limite gratuito" in explain(RuntimeError("429 RESOURCE_EXHAUSTED"))
    assert "chave" in explain(RuntimeError("400 API_KEY_INVALID"))
    assert "demorou" in explain(RuntimeError("Read timed out"))
