"""AI images through Cloudflare Workers AI (FLUX.1 schnell).

Free plan: 10,000 "neurons" per day; one 4-step image costs about 43-58, so roughly
170-230 images a day. Needs a free Cloudflare account: ``CLOUDFLARE_ACCOUNT_ID`` and
an API token with Workers AI permission in ``CLOUDFLARE_API_TOKEN``. Nothing is sent
until a user asks for an image. The result goes to the library like any upload.
"""

from __future__ import annotations

import base64
import io
import os

import requests
from PIL import Image

MODEL = "@cf/black-forest-labs/flux-1-schnell"
TERMS = (
    "Cloudflare Workers AI, plano gratuito: 10.000 neurônios por dia (cerca de 170 a 230 imagens), "
    "sem custo; o limite volta à meia-noite UTC (21h em Brasília). Modelo FLUX.1 schnell (licença Apache 2.0)."
)
SIZES = {"1:1": (1024, 1024), "9:16": (768, 1365), "4:5": (896, 1120), "16:9": (1365, 768)}


class ImageError(RuntimeError):
    """The image service refused or did not answer; ``message`` is shown to the person."""


def credentials() -> tuple[str, str]:
    return os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip(), os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()


def status() -> tuple[bool, str]:
    account, token = credentials()
    if account and token:
        return True, ""
    return False, (
        "Para gerar imagens grátis, crie uma conta gratuita na Cloudflare e guarde CLOUDFLARE_ACCOUNT_ID e "
        "CLOUDFLARE_API_TOKEN nos segredos do Codespace."
    )


def _fit(data: bytes, aspect: str) -> bytes:
    """The model draws a square; crop the centre to the chosen format and save as PNG."""
    width, height = SIZES.get(aspect, SIZES["1:1"])
    image = Image.open(io.BytesIO(data)).convert("RGB")
    target = width / height
    w, h = image.size
    if w / h > target:
        new_w = round(h * target)
        image = image.crop(((w - new_w) // 2, 0, (w - new_w) // 2 + new_w, h))
    elif w / h < target:
        new_h = round(w / target)
        image = image.crop((0, (h - new_h) // 2, w, (h - new_h) // 2 + new_h))
    out = io.BytesIO()
    image.save(out, "PNG", optimize=True)
    return out.getvalue()


def generate(prompt: str, aspect: str = "1:1", *, steps: int = 4, session=requests) -> bytes:
    account, token = credentials()
    if not (account and token):
        raise ImageError(status()[1])
    url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{MODEL}"
    try:
        response = session.post(url, headers={"Authorization": f"Bearer {token}"}, json={"prompt": prompt[:2048], "steps": steps}, timeout=120)
    except requests.RequestException as exc:
        raise ImageError("O serviço de imagens não respondeu. Tente de novo.") from exc
    if response.status_code in (401, 403):
        raise ImageError("A Cloudflare recusou a chave (confira CLOUDFLARE_ACCOUNT_ID e CLOUDFLARE_API_TOKEN).")
    if response.status_code == 429:
        raise ImageError("Limite grátis de imagens do dia atingido. Ele volta à meia-noite UTC (21h em Brasília).")
    try:
        body = response.json()
    except ValueError:
        body = {}
    image = (body.get("result") or {}).get("image") if isinstance(body, dict) else None
    if response.status_code >= 400 or not image:
        errors = body.get("errors") if isinstance(body, dict) else None
        detail = "; ".join(str(e.get("message", e)) for e in errors or [] if e) or f"HTTP {response.status_code}"
        if "quota" in detail.lower() or "limit" in detail.lower():
            raise ImageError("Limite grátis de imagens do dia atingido. Ele volta à meia-noite UTC (21h em Brasília).")
        raise ImageError(f"O serviço de imagens não gerou a imagem ({detail[:200]}).")
    return _fit(base64.b64decode(image), aspect)
