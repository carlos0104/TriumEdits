"""ElevenLabs account helpers: the voices this key can use and the real plan.

The key stays on the server. Nothing here returns the key or raw error bodies.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import requests
from loguru import logger

API = "https://api.elevenlabs.io"
TIMEOUT = (8.0, 15.0)

# ElevenLabs' built-in (premade) voices. Every account can speak with them,
# and the multilingual model reads Portuguese with any of them. Used when the
# key cannot list voices (for example, without the "Voices: Read" permission).
PREMADE_VOICES: tuple[tuple[str, str], ...] = (
    ("EXAVITQu4vr4xnSDxMaL", "Sarah (feminina)"),
    ("FGY2WhTYpPnrIDTdsKH5", "Laura (feminina)"),
    ("XrExE9yKIg1WjnnlVkGX", "Matilda (feminina)"),
    ("cgSgspJ2msm6clMCkdW9", "Jessica (feminina)"),
    ("Xb7hH8MSUJpSbSDYk0k2", "Alice (feminina)"),
    ("pFZP5JQG7iQjIQuC4Bku", "Lily (feminina)"),
    ("hpp4J3VqNfWAUOO0d1Us", "Bella (feminina)"),
    ("SAz9YHcvj6GT2YYXdXww", "River (neutra)"),
    ("nPczCjzI2devNBz1zQrb", "Brian (masculina)"),
    ("TX3LPaxmHKxFdv7VOQHJ", "Liam (masculina)"),
    ("JBFqnCBsd6RMkjVDRZzb", "George (masculina)"),
    ("CwhRBWXzGAHq8TQ4Fs17", "Roger (masculina)"),
    ("IKne3meq5aSn9XLyUdCD", "Charlie (masculina)"),
    ("bIHbv24MWmeRgasZH58o", "Will (masculina)"),
    ("cjVigY5qzO86Huf0OWal", "Eric (masculina)"),
    ("iP95p4xoKVk53GoZ742B", "Chris (masculina)"),
    ("onwK4e9ZLuTAKqWW03F9", "Daniel (masculina)"),
    ("pNInz6obpgDQGcFmaJgB", "Adam (masculina)"),
    ("pqHfZKP75CvOlQylNhV4", "Bill (masculina)"),
)

TIER_NAMES = {
    "free": "Free", "starter": "Starter", "creator": "Creator", "pro": "Pro",
    "scale": "Scale", "business": "Business", "enterprise": "Enterprise",
}


class AccountError(RuntimeError):
    """A pt-BR message that is safe to show to the user."""

    def __init__(self, message: str, *, fallback_ok: bool):
        super().__init__(message)
        self.fallback_ok = fallback_ok


@dataclass
class Catalog:
    voices: list[tuple[str, str, str | None]] = field(default_factory=list)  # (voice_id, name, language)
    note: str = ""


def _detail(response: requests.Response) -> tuple[str, str]:
    try:
        detail = response.json().get("detail")
    except Exception:
        return "", ""
    if isinstance(detail, dict):
        return str(detail.get("status") or ""), str(detail.get("message") or "")
    return "", str(detail or "")


def _get(path: str, api_key: str, params: dict | None = None) -> dict:
    try:
        response = requests.get(
            API + path, params=params, headers={"xi-api-key": api_key}, timeout=TIMEOUT, allow_redirects=False,
        )
    except requests.RequestException as exc:
        logger.warning(f"elevenlabs {path}: network error {type(exc).__name__}")
        raise AccountError("O servidor não conseguiu falar com a ElevenLabs agora (rede).", fallback_ok=True) from None
    try:
        if response.status_code == 200:
            data = response.json()
            if isinstance(data, dict):
                return data
            raise AccountError("A ElevenLabs devolveu uma resposta inesperada.", fallback_ok=True)
        status, message = _detail(response)
        logger.warning(f"elevenlabs {path}: HTTP {response.status_code} {status}")
        if status == "missing_permissions" or "permission" in message.lower():
            raise AccountError("missing_permissions", fallback_ok=True)
        if response.status_code in (401, 403):
            raise AccountError(
                "A ElevenLabs recusou a chave (ELEVENLABS_API_KEY inválida ou apagada). "
                "Crie uma chave nova em elevenlabs.io > Developers > API Keys e atualize o segredo no GitHub.",
                fallback_ok=False,
            )
        if response.status_code == 429:
            raise AccountError("A ElevenLabs pediu para esperar (muitas consultas). Tente em 1 minuto.", fallback_ok=True)
        raise AccountError(f"A ElevenLabs respondeu com erro {response.status_code}.", fallback_ok=True)
    finally:
        response.close()


def _language(labels: object, verified: object) -> str | None:
    if isinstance(labels, dict):
        lang = str(labels.get("language") or "").lower()
        accent = str(labels.get("accent") or "").lower()
        if lang == "pt" or "brazil" in accent or "portug" in accent:
            return "pt-BR" if ("brazil" in accent or lang == "pt" and "portug" not in accent) else "pt-PT"
        if lang:
            return lang
    if isinstance(verified, list):
        for item in verified:
            if isinstance(item, dict) and str(item.get("language") or "").lower() == "pt":
                return "pt-BR"
    return None


def premade_catalog(note: str) -> Catalog:
    return Catalog(voices=[(vid, name, None) for vid, name in PREMADE_VOICES], note=note)


def list_voices(api_key: str) -> Catalog:
    """All voices of the account (premade, cloned, added from the library), not only favourites."""
    try:
        voices: list[tuple[str, str, str | None]] = []
        seen: set[str] = set()
        params: dict = {"page_size": 100}
        for _ in range(10):
            data = _get("/v2/voices", api_key, params)
            for entry in data.get("voices") or []:
                if not isinstance(entry, dict):
                    continue
                vid, name = entry.get("voice_id"), entry.get("name")
                if not (isinstance(vid, str) and vid and isinstance(name, str) and name) or vid in seen:
                    continue
                if entry.get("status") == "disabled":
                    continue
                seen.add(vid)
                voices.append((vid, name, _language(entry.get("labels"), entry.get("verified_languages"))))
            token = data.get("next_page_token")
            if not data.get("has_more") or not isinstance(token, str) or not token:
                break
            params["next_page_token"] = token
    except AccountError as exc:
        if not exc.fallback_ok:
            raise
        if str(exc) == "missing_permissions":
            return premade_catalog(
                "Sua chave da ElevenLabs não tem a permissão \"Voices: Read\", então mostramos as vozes padrão. "
                "Para ver as suas vozes (como as brasileiras), edite a chave em elevenlabs.io > Developers > API Keys "
                "e ative \"Voices: Read\"."
            )
        return premade_catalog(f"{exc} Mostrando as vozes padrão da ElevenLabs.")
    if not voices:
        return premade_catalog("Sua conta ainda não tem vozes próprias; mostrando as vozes padrão da ElevenLabs.")
    # Portuguese voices first, then the rest in the order ElevenLabs sent them.
    voices.sort(key=lambda v: 0 if (v[2] or "").startswith("pt") else 1)
    return Catalog(voices=voices)


_plan_cache: dict[str, tuple[float, str]] = {}


def plan_summary(api_key: str) -> str:
    """'Seu plano na ElevenLabs: Free · 1.234 de 10.000 créditos usados (renova em 05/01).' or a reason."""
    cached = _plan_cache.get(api_key)
    if cached and time.monotonic() - cached[0] < 300:
        return cached[1]
    try:
        data = _get("/v1/user/subscription", api_key)
        tier = str(data.get("tier") or "").strip().lower()
        used, limit = data.get("character_count"), data.get("character_limit")
        text = f"Seu plano na ElevenLabs: {TIER_NAMES.get(tier, tier.title() or 'desconhecido')}"
        if isinstance(used, int) and isinstance(limit, int) and limit > 0:
            text += f" · {used:,} de {limit:,} créditos usados".replace(",", ".")
            reset = data.get("next_character_count_reset_unix")
            if isinstance(reset, int) and reset > 0:
                text += f" (renova em {time.strftime('%d/%m', time.gmtime(reset))})"
        text += "."
    except AccountError as exc:
        if str(exc) == "missing_permissions":
            text = "Não deu para ler seu plano: a chave da ElevenLabs não tem a permissão \"User: Read\"."
        else:
            text = f"Não deu para ler seu plano agora. {exc}"
    _plan_cache[api_key] = (time.monotonic(), text)
    return text
