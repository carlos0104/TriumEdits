"""Text model (LLM) adapter for the automatic creator.

Reuses the inherited MoneyPrinterTurbo LLM engine (``app.services.llm``), which
already speaks to ~40 providers (Gemini, OpenAI, DeepSeek, OpenRouter, Ollama…).
The provider and key come from ``config.toml`` ``[app]`` like before, or from the
``TRIUM_LLM_*`` environment variables, which take precedence. Nothing is sent to
a provider until a user asks the creator to write a script.
"""

from __future__ import annotations

import os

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
