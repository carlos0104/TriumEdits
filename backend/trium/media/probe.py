"""Read media metadata with FFprobe. Also the file validator: a file FFprobe
cannot decode is rejected instead of trusting its extension or MIME type."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from trium.db.models import MediaKind

# Single-frame image codecs FFprobe reports as "video" streams.
_IMAGE_CODECS = {"png", "mjpeg", "webp", "gif", "bmp", "tiff", "jpegls", "jpeg2000"}
_IMAGE_FORMATS = {"image2", "png_pipe", "jpeg_pipe", "webp_pipe", "bmp_pipe", "tiff_pipe", "gif"}


class ProbeError(RuntimeError):
    pass


@dataclass(frozen=True)
class ProbeResult:
    kind: MediaKind
    format_name: str
    duration_seconds: float | None
    width: int | None
    height: int | None
    fps: float | None
    has_audio: bool
    raw: dict = field(repr=False)


def _fps(stream: dict) -> float | None:
    for key in ("avg_frame_rate", "r_frame_rate"):
        value = stream.get(key)
        if value and value != "0/0":
            try:
                rate = float(Fraction(value))
            except (ValueError, ZeroDivisionError):
                continue
            if rate > 0:
                return round(rate, 3)
    return None


def probe(path: str | Path, *, ffprobe: str = "ffprobe", timeout: float = 60) -> ProbeResult:
    cmd = [
        ffprobe,
        "-v", "error",
        # Only local files: never let a crafted file make FFprobe fetch URLs.
        "-protocol_whitelist", "file",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise ProbeError("ffprobe timed out") from exc
    except FileNotFoundError as exc:
        raise ProbeError(f"ffprobe not found: {ffprobe}") from exc
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()[:500]
        raise ProbeError(f"unsupported or corrupt media file: {detail}")
    data = json.loads(proc.stdout or b"{}")
    streams = data.get("streams") or []
    fmt = data.get("format") or {}
    format_name = str(fmt.get("format_name", ""))

    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    duration = fmt.get("duration")
    duration_seconds = float(duration) if duration not in (None, "N/A") else None

    if video is not None:
        is_image = (
            video.get("codec_name") in _IMAGE_CODECS
            and (format_name in _IMAGE_FORMATS or format_name.endswith("_pipe"))
            and not has_audio
        )
        kind = MediaKind.IMAGE if is_image else MediaKind.VIDEO
        width = int(video["width"]) if video.get("width") else None
        height = int(video["height"]) if video.get("height") else None
        fps = None if is_image else _fps(video)
        if is_image:
            duration_seconds = None
    elif has_audio:
        kind, width, height, fps = MediaKind.AUDIO, None, None, None
    else:
        raise ProbeError("file has no audio or video stream")

    return ProbeResult(
        kind=kind,
        format_name=format_name,
        duration_seconds=duration_seconds,
        width=width,
        height=height,
        fps=fps,
        has_audio=has_audio,
        raw=data,
    )
