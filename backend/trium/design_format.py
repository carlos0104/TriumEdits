"""Editable design document (schema version 1): posts, stories, covers and banners.

Like video projects, a design never holds image bytes, only references to
library assets, so the originals stay untouched and every save is a revision.
Coordinates are canvas pixels; a layer's box is (x, y) top-left plus width and
height, rotated around its centre. Layers are drawn in list order (first = bottom).
The browser draws the same document for the preview and for the exported PNG/JPG.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = 1

Hex = Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?$")]

# Open-licensed (OFL) fonts bundled with the web app; keep in sync with web/src/design/fonts.ts.
FONTS = ("Inter", "Montserrat", "Poppins", "Oswald", "Bebas Neue", "Playfair Display", "Lora", "Pacifico")
FontFamily = Literal["Inter", "Montserrat", "Poppins", "Oswald", "Bebas Neue", "Playfair Display", "Lora", "Pacifico"]

PRESETS: dict[str, tuple[str, int, int]] = {
    "post": ("Post quadrado (Instagram/Facebook)", 1080, 1080),
    "retrato": ("Post retrato 4:5", 1080, 1350),
    "story": ("Story / Status 9:16", 1080, 1920),
    "capa-youtube": ("Capa de vídeo do YouTube", 1280, 720),
    "banner": ("Banner 16:9", 1920, 1080),
    "a4": ("Folheto A4 (impressão)", 2480, 3508),
}


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _LayerBase(_Model):
    id: str = Field(min_length=1, max_length=64)
    name: str = Field(default="", max_length=120)
    x: float = Field(ge=-20000, le=20000)
    y: float = Field(ge=-20000, le=20000)
    width: float = Field(gt=0, le=20000)
    height: float = Field(gt=0, le=20000)
    rotation: float = Field(default=0.0, ge=-360, le=360)
    opacity: float = Field(default=1.0, ge=0, le=1)
    hidden: bool = False
    locked: bool = False


class Adjustments(_Model):
    brightness: float = Field(default=0.0, ge=-1, le=1)
    contrast: float = Field(default=1.0, ge=0, le=3)
    saturation: float = Field(default=1.0, ge=0, le=3)


class ImageLayer(_LayerBase):
    type: Literal["image"]
    asset_id: uuid.UUID
    fit: Literal["cover", "contain", "fill"] = "cover"
    flip_x: bool = False
    radius: float = Field(default=0.0, ge=0, le=10000)
    adjustments: Adjustments = Field(default_factory=Adjustments)


class TextLayer(_LayerBase):
    type: Literal["text"]
    text: str = Field(max_length=5000)
    font_family: FontFamily = "Inter"
    font_size: float = Field(default=64, gt=0, le=2000)
    bold: bool = False
    italic: bool = False
    color: Hex = "#FFFFFF"
    align: Literal["left", "center", "right"] = "center"
    line_height: float = Field(default=1.2, ge=0.5, le=4)
    letter_spacing: float = Field(default=0.0, ge=-50, le=200)
    uppercase: bool = False
    background: Hex | None = None
    shadow: bool = False


class ShapeLayer(_LayerBase):
    type: Literal["shape"]
    shape: Literal["rect", "ellipse"]
    fill: Hex | None = "#7C3AED"
    stroke: Hex | None = None
    stroke_width: float = Field(default=0.0, ge=0, le=500)
    radius: float = Field(default=0.0, ge=0, le=10000)


Layer = Annotated[ImageLayer | TextLayer | ShapeLayer, Field(discriminator="type")]


class DesignCanvas(_Model):
    width: int = Field(gt=0, le=8000)
    height: int = Field(gt=0, le=8000)
    background: Hex = "#FFFFFF"
    preset: str | None = Field(default=None, max_length=40)


class DesignDocument(_Model):
    schema_version: Literal[1] = SCHEMA_VERSION
    type: Literal["design"] = "design"
    canvas: DesignCanvas
    layers: list[Layer] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def _unique_ids(self) -> DesignDocument:
        ids = [layer.id for layer in self.layers]
        if len(ids) != len(set(ids)):
            raise ValueError("layer ids must be unique")
        return self

    def asset_ids(self) -> set[uuid.UUID]:
        return {layer.asset_id for layer in self.layers if isinstance(layer, ImageLayer)}

    def aspect_label(self) -> str:
        from math import gcd

        w, h = self.canvas.width, self.canvas.height
        d = gcd(w, h)
        return f"{w // d}:{h // d}" if max(w // d, h // d) <= 32 else f"{w}×{h}"


def new_design(preset: str | None = "post", width: int | None = None, height: int | None = None) -> DesignDocument:
    if preset in PRESETS:
        _, width, height = PRESETS[preset]
    elif not (width and height):
        raise ValueError("custom designs need width and height")
    else:
        preset = None
    return DesignDocument(canvas=DesignCanvas(width=width, height=height, preset=preset))
