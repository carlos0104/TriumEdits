"""Text model (LLM) adapter for the automatic creator.

Reuses the inherited MoneyPrinterTurbo LLM engine (``app.services.llm``), which
already speaks to ~40 providers (Gemini, OpenAI, DeepSeek, OpenRouter, Ollama…).
The provider and key come from ``config.toml`` ``[app]`` like before, or from the
``TRIUM_LLM_*`` environment variables, which take precedence. Nothing is sent to
a provider until a user asks the creator to write a script.
"""

from __future__ import annotations

import os

from loguru import logger

from trium.providers.base import Capability, Provider, ProviderError, ProviderInfo, ProviderStatus, Runtime

FREE_HINT = (
    "Opções sem custo: Gemini (plano gratuito do Google AI Studio, sem cartão; no plano gratuito o Google pode usar "
    "os textos para melhorar os modelos) ou Ollama rodando no próprio servidor."
)


def _app_config() -> dict:
    """The inherited [app] config with TRIUM_LLM_* overrides applied."""
    from app.config import config

    app = dict(config.app)
    provider = os.environ.get("TRIUM_LLM_PROVIDER", "").strip().lower()
    if provider:
        app["llm_provider"] = provider
    name = str(app.get("llm_provider", "")).lower()
    for env, suffix in (("TRIUM_LLM_API_KEY", "api_key"), ("TRIUM_LLM_MODEL", "model_name"), ("TRIUM_LLM_BASE_URL", "base_url")):
        value = os.environ.get(env, "").strip()
        if value and name:
            app[f"{name}_{suffix}"] = value
    return app


class InheritedLLM(Provider):
    info = ProviderInfo(
        name="llm",
        display_name="Modelo de texto",
        capabilities=frozenset({Capability.LLM}),
        runtime=Runtime.API,
        license="Depende do provedor configurado",
        usage_terms="Os termos e limites são os do provedor configurado no servidor. " + FREE_HINT,
    )

    def provider_name(self) -> str:
        return str(_app_config().get("llm_provider", "")).lower()

    def status(self) -> ProviderStatus:
        from app.models.llm_provider import get_llm_provider

        app = _app_config()
        name = str(app.get("llm_provider", "")).lower()
        spec = get_llm_provider(name)
        if spec is None:
            return ProviderStatus(False, "Nenhum modelo de texto configurado. " + FREE_HINT)
        if name != "ollama" and spec.requires_api_key and not str(app.get(spec.config_key("api_key"), "")).strip():
            return ProviderStatus(False, f"Falta a chave do provedor “{spec.default_label}” no servidor (TRIUM_LLM_API_KEY). " + FREE_HINT)
        return ProviderStatus(True)

    def complete(self, prompt: str, *, timeout: float = 90) -> str:
        self.require_configured()
        from app.services.llm import _generate_response

        try:
            return _generate_response(prompt, app_config=_app_config(), request_timeout=timeout, max_retries=1)
        except Exception as exc:  # the inherited engine raises plain exceptions
            raise ProviderError(self.info.name, str(exc), retryable=True) from exc

    def sees_images(self) -> bool:
        """Whether ``complete_json`` can send pictures along with the text."""
        return self.provider_name() == "gemini"

    def complete_json(self, prompt: str, *, timeout: float = 120, images: list[bytes] | None = None) -> str:
        """Like ``complete`` but for an answer that must be a JSON object.

        Gemini is asked for JSON directly (``application/json``) with room for its
        "thinking" tokens, which otherwise eat the inherited engine's 2048-token
        budget and leave a cut-off or prose answer. Other providers use the
        inherited engine.
        """
        self.require_configured()
        if self.provider_name() != "gemini":
            from app.services.llm import _json_answer

            with _json_answer():
                return self.complete(prompt, timeout=timeout)
        return _gemini_json(prompt, _app_config(), timeout, images or [])


# Models tried in order when none is set in TRIUM_LLM_MODEL. Flash models are on the free
# AI Studio plan; the inherited default (a "pro" preview) often has no free quota.
GEMINI_FREE_MODELS = ("gemini-flash-latest", "gemini-2.5-flash", "gemini-flash-lite-latest")
_working_model: dict[str, str] = {}


def _try_next_model(exc: Exception) -> bool:
    """Errors that another model may not have: no quota, unknown model, unsupported input."""
    text = str(exc).upper()
    return any(k in text for k in ("429", "RESOURCE_EXHAUSTED", "QUOTA", "404", "NOT_FOUND", "NOT SUPPORTED", "UNSUPPORTED", "PERMISSION_DENIED"))


def gemini_models(app: dict) -> list[str]:
    from app.models.llm_provider import get_llm_provider

    spec = get_llm_provider("gemini")
    chosen = (os.environ.get("TRIUM_LLM_MODEL") or "").strip()
    models = [chosen] if chosen else []
    if _working_model.get("gemini"):
        models.append(_working_model["gemini"])
    models += list(GEMINI_FREE_MODELS)
    models.append(spec.resolve_model_name(app.get(spec.config_key("model_name"), "")))
    return list(dict.fromkeys(m for m in models if m))


def _gemini_json(prompt: str, app: dict, timeout: float, images: list[bytes] = ()) -> str:
    from google import genai
    from google.genai import types

    from app.models.llm_provider import get_llm_provider

    spec = get_llm_provider("gemini")
    base_url = app.get(spec.config_key("base_url"), "")
    config = types.GenerateContentConfig(
        temperature=0.7,
        max_output_tokens=16384,
        response_mime_type="application/json",
        http_options=types.HttpOptions(timeout=int(timeout * 1000), base_url=base_url or None),
    )
    contents = [types.Part.from_bytes(data=img, mime_type="image/jpeg") for img in images] + [prompt] if images else prompt
    failures = []
    with genai.Client(api_key=app.get(spec.config_key("api_key"), "")) as client:
        for model in gemini_models(app):
            try:
                response = client.models.generate_content(model=model, contents=contents, config=config)
            except Exception as exc:
                failures.append(f"{model}: {str(exc)[:300]}")
                logger.warning(f"gemini ({model}) falhou: {str(exc)[:300]}")
                if _try_next_model(exc):
                    continue
                raise ProviderError("llm", "; ".join(failures), retryable=True) from exc
            _working_model["gemini"] = model
            return _gemini_text(response, model)
    raise ProviderError("llm", "; ".join(failures), retryable=True)


def _gemini_text(response, model: str) -> str:
    candidates = getattr(response, "candidates", None) or []
    finish = getattr(candidates[0], "finish_reason", None) if candidates else None
    feedback = getattr(response, "prompt_feedback", None)
    text = None
    try:
        text = response.text
    except Exception:  # blocked answers raise here in some SDK versions
        pass
    if not text:
        reason = getattr(feedback, "block_reason", None) or getattr(finish, "value", finish) or "sem texto"
        raise ProviderError("llm", f"gemini ({model}) não devolveu texto: {reason}", retryable=True)
    if str(getattr(finish, "value", finish) or "").upper() == "MAX_TOKENS":
        logger.warning(f"gemini ({model}) parou no limite de tokens; tentando ler mesmo assim")
    return text


def explain_provider_error(exc: Exception) -> str:
    """A short reason in Portuguese for the person, without secrets."""
    text = str(exc).upper()
    if "API_KEY_INVALID" in text or "API KEY NOT VALID" in text or "UNAUTHENTICATED" in text:
        return "A chave do Gemini foi recusada. Confira o segredo TRIUM_LLM_API_KEY."
    if "429" in text or "RESOURCE_EXHAUSTED" in text or "QUOTA" in text:
        return "O limite gratuito do Gemini acabou por agora. Espere 1 ou 2 minutos e tente de novo (o limite diário volta por volta das 5h, horário de Brasília)."
    if "TIMEOUT" in text or "TIMED OUT" in text or "DEADLINE" in text:
        return "O Gemini demorou demais para responder. Tente de novo; vídeos mais curtos ajudam."
    return "O modelo de texto não respondeu. Tente de novo."
