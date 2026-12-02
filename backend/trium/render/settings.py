"""Export settings: formats, quality levels and presets for each network.

A preset is only a starting point. Every value can be changed before exporting,
and ``resolve`` turns the choices into the exact numbers FFmpeg will use, which
the dialog shows as a preview before the job starts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

QUALITIES: dict[str, dict] = {
    # crf: lower is better; max_side limits the long edge (None = canvas size).
    "alta": {"crf": 18, "max_side": None, "audio_bitrate": 192, "label": "Alta (tamanho do projeto)"},
    "padrao": {"crf": 21, "max_side": None, "audio_bitrate": 160, "label": "Padrão"},
    "leve": {"crf": 26, "max_side": 1280, "audio_bitrate": 128, "label": "Leve (até 720p, para WhatsApp)"},
}

# WebM (VP9) uses a different CRF scale; these give similar visual quality.
WEBM_CRF = {"alta": 28, "padrao": 32, "leve": 37}

Format = Literal["mp4", "webm"]


@dataclass(frozen=True)
class Preset:
    id: str
    label: str
    aspect_ratios: tuple[str, ...]
    long_side: int
    fps: int
    quality: str
    audio_bitrate: int
    tip: str


PRESETS: dict[str, Preset] = {
    p.id: p
    for p in (
        Preset("reels", "Instagram Reels", ("9:16",), 1920, 30, "padrao", 128, "Vertical em tela cheia, 1080×1920."),
        Preset("stories", "Instagram Stories", ("9:16",), 1920, 30, "padrao", 128, "Deixe textos longe do topo e da base, onde ficam os botões."),
        Preset("feed", "Instagram Feed", ("4:5", "1:1"), 1350, 30, "padrao", 128, "Retrato 4:5 ocupa mais espaço no feed que o quadrado."),
        Preset("whatsapp", "WhatsApp Status", ("9:16",), 1280, 30, "leve", 96, "Arquivo leve para enviar rápido pelo celular."),
        Preset("youtube", "YouTube", ("16:9",), 1920, 30, "alta", 192, "Horizontal em Full HD."),
        Preset("shorts", "YouTube Shorts", ("9:16",), 1920, 30, "padrao", 128, "Vertical, 1080×1920."),
        Preset("tiktok", "TikTok", ("9:16",), 1920, 30, "padrao", 128, "Vertical, 1080×1920."),
    )
}


class ExportSettings(BaseModel):
    """What the person chose. Empty fields fall back to the preset, then to the quality level."""

    preset: str | None = Field(default=None, max_length=32)
    format: Format = "mp4"
    quality: str | None = Field(default=None, pattern="^(alta|padrao|leve)$", description="Default: the preset's, else padrao.")
    long_side: int | None = Field(default=None, ge=240, le=3840, description="Long edge in pixels; never upscales.")
    fps: int | None = Field(default=None, ge=12, le=60)
    video_bitrate_kbps: int | None = Field(default=None, ge=300, le=50000, description="Fixed bitrate instead of constant quality.")
    audio: bool = True
    audio_bitrate_kbps: int | None = Field(default=None, ge=48, le=320)


@dataclass(frozen=True)
class ResolvedExport:
    format: Format
    width: int
    height: int
    fps: float
    crf: int | None
    video_bitrate_kbps: int | None
    audio: bool
    audio_bitrate_kbps: int
    video_codec: str
    audio_codec: str
    mime: str
    extension: str

    def estimated_bytes(self, seconds: float) -> int | None:
        """Only knowable with a fixed bitrate; constant quality depends on the footage."""
        if not self.video_bitrate_kbps:
            return None
        audio = self.audio_bitrate_kbps if self.audio else 0
        return int((self.video_bitrate_kbps + audio) * 1000 / 8 * seconds)

    def describe(self) -> str:
        parts = [f"{self.width}×{self.height}", f"{self.fps:g} fps", f"{self.extension.upper()} {self.video_codec}"]
        parts.append(f"{self.video_bitrate_kbps} kbps" if self.video_bitrate_kbps else f"qualidade constante (CRF {self.crf})")
        parts.append(f"áudio {self.audio_codec} {self.audio_bitrate_kbps} kbps" if self.audio else "sem áudio")
        return " · ".join(parts)


def _even(value: float) -> int:
    return max(2, int(round(value / 2)) * 2)


def preset_compatible(preset: Preset, aspect_ratio: str) -> bool:
    return aspect_ratio in preset.aspect_ratios


def resolve(settings: ExportSettings, *, canvas_width: int, canvas_height: int, canvas_fps: float, aspect_ratio: str) -> ResolvedExport:
    preset = PRESETS.get(settings.preset) if settings.preset else None
    if settings.preset and preset is None:
        raise ValueError("Preset de exportação desconhecido.")
    if preset is not None and not preset_compatible(preset, aspect_ratio):
        formats = " ou ".join(preset.aspect_ratios)
        raise ValueError(f"O preset {preset.label} é para projetos {formats}; este projeto é {aspect_ratio}.")
    quality_id = settings.quality or (preset.quality if preset else "padrao")
    quality = QUALITIES[quality_id]
    long_side = settings.long_side or (preset.long_side if preset else None) or quality["max_side"]
    w, h = canvas_width, canvas_height
    if long_side and max(w, h) > long_side:  # only scale down
        ratio = long_side / max(w, h)
        w, h = _even(w * ratio), _even(h * ratio)
    fps = float(settings.fps or (preset.fps if preset else 0) or canvas_fps)
    audio_bitrate = settings.audio_bitrate_kbps or (preset.audio_bitrate if preset else quality["audio_bitrate"])
    webm = settings.format == "webm"
    return ResolvedExport(
        format=settings.format,
        width=w,
        height=h,
        fps=fps,
        crf=None if settings.video_bitrate_kbps else (WEBM_CRF[quality_id] if webm else quality["crf"]),
        video_bitrate_kbps=settings.video_bitrate_kbps,
        audio=settings.audio,
        audio_bitrate_kbps=audio_bitrate,
        video_codec="VP9" if webm else "H.264",
        audio_codec="Opus" if webm else "AAC",
        mime="video/webm" if webm else "video/mp4",
        extension="webm" if webm else "mp4",
    )


def output_args(r: ResolvedExport) -> list[str]:
    """Encoder arguments after the filter graph and maps."""
    if r.format == "webm":
        video = ["-c:v", "libvpx-vp9", "-deadline", "good", "-cpu-used", "4", "-row-mt", "1"]
        video += ["-b:v", f"{r.video_bitrate_kbps}k"] if r.video_bitrate_kbps else ["-crf", str(r.crf), "-b:v", "0"]
        audio = ["-c:a", "libopus", "-b:a", f"{r.audio_bitrate_kbps}k", "-ar", "48000"]
        container: list[str] = []
    else:
        video = ["-c:v", "libx264", "-preset", "veryfast"]
        if r.video_bitrate_kbps:
            video += ["-b:v", f"{r.video_bitrate_kbps}k", "-maxrate", f"{int(r.video_bitrate_kbps * 1.5)}k", "-bufsize", f"{r.video_bitrate_kbps * 2}k"]
        else:
            video += ["-crf", str(r.crf)]
        audio = ["-c:a", "aac", "-b:a", f"{r.audio_bitrate_kbps}k", "-ar", "48000"]
        container = ["-movflags", "+faststart"]
    return video + ["-pix_fmt", "yuv420p", "-r", f"{r.fps:g}"] + (audio if r.audio else ["-an"]) + container
