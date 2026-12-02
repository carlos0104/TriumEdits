"""Branded art: an AI background in the brand's colours with the real logo on top.

The AI never redraws the logo. Gemini (free) looks at the logo and, optionally, a
style reference, and writes the background prompt; FLUX schnell (free Cloudflare
plan) draws the background; the logo and the texts go on top as separate layers
of an editable design, so everything can still be moved or changed in the editor.
Without Gemini, the colours are read from the logo pixels and the prompt is built
here. The person's original files are never changed: a logo with a plain
background gets a new transparent copy in the library.
"""

from __future__ import annotations

import io
import json
import re
import uuid
from collections import Counter

from loguru import logger
from PIL import Image, ImageDraw
from sqlalchemy.orm import Session

from trium import images
from trium.db.models import Blob, MediaAsset, MediaKind, MediaSource, Project, ProjectAsset, ProjectKind, ProjectRevision
from trium.design_format import PRESETS, SCHEMA_VERSION, DesignDocument, new_design

PRESET_BY_ASPECT = {"1:1": "post", "4:5": "retrato", "9:16": "story", "16:9": "banner"}
NO_TEXT = "no text, no letters, no words, no typography, no logo, no watermark"


class ArtError(RuntimeError):
    """Shown to the person as is."""


def _hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def _luma(rgb: tuple[int, int, int]) -> float:
    r, g, b = rgb
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def palette(image: Image.Image, count: int = 5) -> list[str]:
    """Main colours of a logo, most used first, ignoring transparency and the plain background."""
    rgba = image.convert("RGBA")
    rgba.thumbnail((160, 160))
    pixels = [p[:3] for p in (rgba.get_flattened_data() if hasattr(rgba, 'get_flattened_data') else rgba.getdata()) if p[3] > 200]
    if not pixels:
        return []
    corners = {rgba.getpixel((0, 0))[:3], rgba.getpixel((rgba.width - 1, rgba.height - 1))[:3]}
    quantized = Counter((r // 24 * 24 + 12, g // 24 * 24 + 12, b // 24 * 24 + 12) for r, g, b in pixels)
    out: list[tuple[int, int, int]] = []
    for colour, _ in quantized.most_common(40):
        if any(sum(abs(a - b) for a, b in zip(colour, c)) < 40 for c in corners):
            continue  # the logo's own background
        if any(sum(abs(a - b) for a, b in zip(colour, c)) < 60 for c in out):
            continue
        out.append(tuple(min(255, v) for v in colour))
        if len(out) == count:
            break
    return [_hex(c) for c in out]


def transparent_copy(data: bytes) -> bytes | None:
    """A PNG with the plain background removed, or None when the logo is already transparent or busy."""
    image = Image.open(io.BytesIO(data))
    if image.mode in ("RGBA", "LA", "P") and "A" in image.convert("RGBA").getbands():
        alpha = image.convert("RGBA").getchannel("A")
        if alpha.getextrema()[0] < 250:
            return None  # already has transparency
    rgba = image.convert("RGBA")
    w, h = rgba.size
    corners = [rgba.getpixel(p)[:3] for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]
    first = corners[0]
    if any(sum(abs(a - b) for a, b in zip(first, c)) > 30 for c in corners):
        return None  # no plain background to remove
    for point in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        if rgba.getpixel(point)[3] != 0:
            ImageDraw.floodfill(rgba, point, (0, 0, 0, 0), thresh=40)
    out = io.BytesIO()
    rgba.save(out, "PNG", optimize=True)
    return out.getvalue()


def _small(data: bytes, size: int = 768) -> bytes:
    image = Image.open(io.BytesIO(data)).convert("RGB")
    image.thumbnail((size, size))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=85)
    return out.getvalue()


def _parse(answer: str) -> dict:
    match = re.search(r"\{.*\}", answer, re.S)
    if not match:
        raise ValueError("no JSON")
    return json.loads(re.sub(r",\s*([}\]])", r"\1", match.group(0)))


def write_prompt(*, wish: str, colours: list[str], aspect: str, logo: bytes | None, reference: bytes | None, llm=None) -> dict:
    """{'prompt': English FLUX prompt, 'text_color': '#hex', 'band_color': '#hex', 'notes': pt-BR}."""
    dark = next((c for c in colours if _luma(tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))) < 110), "#0B1430")
    fallback = {
        "prompt": f"{wish}. Colour palette {', '.join(colours) or 'brand colours'}, professional marketing background, "
                  f"clean composition with empty space at the top and bottom for a logo and a title, high quality, {NO_TEXT}",
        "text_color": "#FFFFFF",
        "band_color": dark,
        "notes": "",
    }
    if llm is None or not (logo or reference):
        if llm is None and (logo or reference):
            fallback["notes"] = "Cores lidas da logo (sem o Gemini configurado, a IA não analisou o estilo)."
        return fallback
    pictures = [_small(b) for b in (logo, reference) if b]
    parts = []
    if logo:
        parts.append(f"Picture {len(parts) + 1} is the company LOGO.")
    if reference:
        parts.append(f"Picture {len(parts) + 1} is a STYLE REFERENCE the person likes (layout, mood, colours).")
    prompt = (
        "You art-direct a social media post for a small business. " + " ".join(parts) + "\n"
        f"What the person wants (Portuguese): {wish!r}. Format {aspect}. Colours measured from the logo: {colours}.\n"
        "The real logo and the title will be placed on top later by software, so the AI image must be ONLY the background "
        "scene: on brand, matching the logo's colours and style (and the reference's mood if given), with calm empty areas "
        "at the top (for the logo) and at the bottom (for the title).\n"
        "Answer with one JSON object: {\"prompt\": \"an English prompt for an image model, 40-90 words, ending with: "
        f"{NO_TEXT}\", \"text_color\": \"#RRGGBB readable over the bottom of the scene\", "
        "\"band_color\": \"#RRGGBB from the brand, for a band behind the title\", "
        "\"notes\": \"one short sentence in Brazilian Portuguese saying which colours and style you used\"}"
    )
    try:
        answer = _parse(llm.complete_json(prompt, images=pictures, timeout=90))
    except Exception as exc:
        logger.warning(f"brand art: Gemini could not read the logo ({type(exc).__name__}); using measured colours")
        fallback["notes"] = "O Gemini não respondeu; usei as cores lidas da logo."
        return fallback
    result = dict(fallback)
    if isinstance(answer.get("prompt"), str) and len(answer["prompt"]) > 20:
        text = answer["prompt"].strip()
        result["prompt"] = text if "no text" in text.lower() else f"{text}, {NO_TEXT}"
    for key in ("text_color", "band_color"):
        value = answer.get(key)
        if isinstance(value, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", value.strip()):
            result[key] = value.strip().upper()
    if isinstance(answer.get("notes"), str):
        result["notes"] = answer["notes"].strip()[:300]
    return result


def layout(aspect: str, *, background_id: str, logo: tuple[str, int, int] | None, headline: str, subtitle: str,
           text_color: str, band_color: str) -> DesignDocument:
    """Background, logo on top, title band at the bottom: every piece its own layer."""
    preset = PRESET_BY_ASPECT.get(aspect, "post")
    _, width, height = PRESETS[preset]
    doc = new_design(preset).model_dump(mode="json")
    doc["canvas"]["background"] = band_color
    layers = [{"id": "fundo", "name": "Fundo (IA)", "type": "image", "asset_id": background_id,
               "x": 0, "y": 0, "width": width, "height": height, "fit": "cover", "locked": False}]
    if logo:
        logo_id, lw, lh = logo
        box_w = width * (0.22 if width > height else 0.34)
        box_h = min(height * 0.2, box_w * lh / max(1, lw))
        box_w = box_h * lw / max(1, lh) if box_h < box_w * lh / max(1, lw) else box_w
        layers.append({"id": "logo", "name": "Logo", "type": "image", "asset_id": logo_id, "fit": "contain",
                       "x": round((width - box_w) / 2), "y": round(height * 0.06), "width": round(box_w), "height": round(box_h)})
    if headline or subtitle:
        band_h = height * (0.26 if subtitle else 0.2)
        layers.append({"id": "faixa", "name": "Faixa do título", "type": "shape", "shape": "rect", "fill": band_color + "CC",
                       "x": 0, "y": round(height - band_h), "width": width, "height": round(band_h)})
        size = round(min(width, height) * 0.075)
        if headline:
            layers.append({"id": "titulo", "name": "Título", "type": "text", "text": headline, "font_family": "Montserrat",
                           "font_size": size, "bold": True, "color": text_color, "align": "center", "shadow": True,
                           "x": round(width * 0.06), "y": round(height - band_h + band_h * 0.12), "width": round(width * 0.88),
                           "height": round(band_h * (0.5 if subtitle else 0.76))})
        if subtitle:
            layers.append({"id": "subtitulo", "name": "Subtítulo", "type": "text", "text": subtitle, "font_family": "Inter",
                           "font_size": round(size * 0.5), "color": text_color, "align": "center",
                           "x": round(width * 0.06), "y": round(height - band_h * 0.36), "width": round(width * 0.88),
                           "height": round(band_h * 0.28)})
    doc["layers"] = layers
    return DesignDocument.model_validate(doc)


def _owned_image(session: Session, owner_id: uuid.UUID, asset_id: str | None) -> MediaAsset | None:
    if not asset_id:
        return None
    asset = session.get(MediaAsset, uuid.UUID(asset_id))
    if asset is None or asset.owner_id != owner_id or asset.deleted_at is not None or asset.kind != MediaKind.IMAGE:
        raise ArtError("A imagem escolhida não foi encontrada na sua Biblioteca.")
    return asset


def create(session: Session, *, owner_id: uuid.UUID, payload: dict, store, llm=None, enqueue=None, progress=None) -> dict:
    """Make the background, add it (and a transparent logo copy) to the library and open a design project."""
    from trium.media.library import import_stream

    report = progress or (lambda *_: None)
    aspect = payload.get("aspect_ratio", "1:1")
    logo_asset = _owned_image(session, owner_id, payload.get("logo_asset_id"))
    ref_asset = _owned_image(session, owner_id, payload.get("reference_asset_id"))

    def read(asset: MediaAsset | None) -> bytes | None:
        if asset is None:
            return None
        blob = session.get(Blob, asset.blob_sha256)
        with store.open(blob.storage_key) as fh:
            return fh.read()

    logo_bytes, ref_bytes = read(logo_asset), read(ref_asset)
    colours = palette(Image.open(io.BytesIO(logo_bytes))) if logo_bytes else []
    report(0.15, "style")
    plan = write_prompt(wish=payload.get("prompt", ""), colours=colours, aspect=aspect, logo=logo_bytes, reference=ref_bytes, llm=llm)

    report(0.35, "drawing")
    try:
        background = images.generate(plan["prompt"], aspect)
    except images.ImageError as exc:
        raise ArtError(str(exc)) from None

    def save(data: bytes, filename: str) -> MediaAsset:
        asset, job = import_stream(session, store, owner_id=owner_id, stream=io.BytesIO(data), original_filename=filename,
                                   source=MediaSource.GENERATED)
        session.commit()
        if job is not None and enqueue is not None:
            enqueue(job, asset)
        return asset

    report(0.8, "layout")
    name = re.sub(r"[^\w\s-]", "", payload.get("headline") or payload.get("prompt") or "arte", flags=re.UNICODE).strip()[:50] or "arte"
    bg_asset = save(background, f"IA - fundo {name}.png")
    logo_layer = None
    if logo_asset is not None and logo_bytes:
        clean = transparent_copy(logo_bytes)
        use = save(clean, f"{logo_asset.title} (sem fundo).png") if clean else logo_asset
        w, h = Image.open(io.BytesIO(clean or logo_bytes)).size
        logo_layer = (str(use.id), w, h)
    doc = layout(aspect, background_id=str(bg_asset.id), logo=logo_layer, headline=(payload.get("headline") or "").strip(),
                 subtitle=(payload.get("subtitle") or "").strip(), text_color=plan["text_color"], band_color=plan["band_color"])
    title = (payload.get("headline") or payload.get("prompt") or "Arte com IA").strip()[:255]
    project = Project(owner_id=owner_id, kind=ProjectKind.DESIGN, title=title)
    session.add(project)
    session.flush()
    revision = ProjectRevision(project_id=project.id, number=1, schema_version=SCHEMA_VERSION, document=doc.model_dump(mode="json"),
                               created_by=owner_id, message="Arte criada com IA")
    session.add(revision)
    session.flush()
    project.current_revision_id = revision.id
    for asset_id in doc.asset_ids():
        session.add(ProjectAsset(project_id=project.id, asset_id=asset_id))
    session.commit()
    return {"project_id": str(project.id), "background_asset_id": str(bg_asset.id), "notes": plan["notes"], "colours": colours}
