"""Small JPEG previews for the library grid."""

from __future__ import annotations

import subprocess
from pathlib import Path

from trium.db.models import MediaKind

THUMB_WIDTH = 480


class ThumbnailError(RuntimeError):
    pass


def make_thumbnail(
    source: str | Path,
    output: str | Path,
    *,
    kind: MediaKind,
    duration_seconds: float | None,
    ffmpeg: str = "ffmpeg",
    timeout: float = 60,
) -> Path:
    if kind not in (MediaKind.VIDEO, MediaKind.IMAGE):
        raise ThumbnailError(f"no thumbnail for {kind.value}")
    cmd = [ffmpeg, "-v", "error", "-y", "-protocol_whitelist", "file"]
    if kind is MediaKind.VIDEO and duration_seconds:
        # A frame from early in the video, but not the (often black) first one.
        cmd += ["-ss", f"{min(1.0, duration_seconds / 2):.3f}"]
    cmd += [
        "-i", str(source),
        "-frames:v", "1",
        "-vf", f"scale='min({THUMB_WIDTH},iw)':-2",
        "-q:v", "4",
        str(output),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise ThumbnailError("ffmpeg timed out") from exc
    out = Path(output)
    if proc.returncode != 0 or not out.is_file() or out.stat().st_size == 0:
        raise ThumbnailError(proc.stderr.decode("utf-8", "replace")[:300])
    return out
