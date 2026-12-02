"""Build the FFmpeg command that renders a project document.

Layout rules match the editor preview (web/src/editor/Preview.tsx):
- Tracks are layers in document order; the first track is at the bottom.
- Media at scale 1 is fitted inside the canvas ("contain"), centred on (x, y).
- A "fade" transition dips the layer to the canvas background around the cut.
- Hidden tracks draw nothing; muted tracks play no sound.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from trium.project_format import MediaClip, ProjectDocument, TextClip, Track
from trium.render.settings import QUALITIES, ExportSettings, ResolvedExport, output_args, resolve

__all__ = ["QUALITIES", "ExportSettings", "build_render", "parse_progress", "RenderError", "MediaInput", "RenderPlan"]

SUPPORTED_TRANSITIONS = {"fade"}
POP_ANIMATIONS = {"pop", "word"}
POP_FROM = 0.7
POP_SECONDS = 0.12


def _expand_animated(clips: list) -> list[tuple]:
    """Split karaoke / one-word captions into one timed piece per word; other clips pass through.

    Each piece is drawn as its own PNG with the spoken word highlighted, so the export needs no
    per-frame text drawing and matches the preview word for word.
    """
    out: list[tuple] = []
    for clip in clips:
        animation = clip.style.animation if isinstance(clip, TextClip) else "none"
        spans = clip.word_spans() if animation in ("karaoke", "word") else []
        if not spans:
            out.append((clip, None))
            continue
        for i, (word, start, end) in enumerate(spans):
            if end - start < 1e-3:
                continue
            update = {"id": f"{clip.id}~{i}", "start": clip.start + start, "duration": end - start, "word_starts": None}
            if animation == "word":
                update["text"] = word
            out.append((clip.model_copy(update=update), 0 if animation == "word" else i))
    return out


class RenderError(ValueError):
    """The document can't be rendered as is (user-facing message)."""


@dataclass(frozen=True)
class MediaInput:
    path: Path
    kind: str  # video | image | audio
    width: int | None
    height: int | None
    has_audio: bool
    duration: float | None


@dataclass
class RenderPlan:
    args: list[str]
    duration: float
    width: int
    height: int
    text_images: list[tuple[TextClip, Path, int | None]] = field(default_factory=list)
    resolved: ResolvedExport | None = None


def _even(value: float) -> int:
    return max(2, int(round(value / 2)) * 2)


def _fit(media_w: int, media_h: int, canvas_w: int, canvas_h: int) -> tuple[float, float]:
    ratio = min(canvas_w / media_w, canvas_h / media_h)
    return media_w * ratio, media_h * ratio


def _num(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".") or "0"


def _atempo_chain(speed: float) -> list[str]:
    # atempo accepts 0.5–2.0 per instance; chain for anything outside.
    filters = []
    while speed > 2.0:
        filters.append("atempo=2.0")
        speed /= 2.0
    while speed < 0.5:
        filters.append("atempo=0.5")
        speed /= 0.5
    if abs(speed - 1.0) > 1e-6:
        filters.append(f"atempo={_num(speed)}")
    return filters


def _fades(track: Track, clip, ordered: list) -> list[tuple[str, float, float]]:
    """(type, start_in_clip_seconds, duration) alpha fades from fade transitions."""
    fades = []
    out = next((t for t in track.transitions if t.after_clip_id == clip.id), None)
    if out is not None:
        half = min(out.duration / 2, clip.duration)
        fades.append(("out", clip.duration - half, half))
    index = next((i for i, c in enumerate(ordered) if c.id == clip.id), 0)  # word pieces are not in the track
    if index > 0:
        previous = ordered[index - 1]
        incoming = next((t for t in track.transitions if t.after_clip_id == previous.id), None)
        if incoming is not None and abs(previous.start + previous.duration - clip.start) < 0.05:
            fades.append(("in", 0.0, min(incoming.duration / 2, clip.duration)))
    return fades


def build_render(
    doc: ProjectDocument,
    media: dict,
    output: Path,
    *,
    quality: str = "padrao",
    settings: ExportSettings | None = None,
    text_dir: Path,
    ffmpeg: str = "ffmpeg",
) -> RenderPlan:
    """Return the FFmpeg argv. ``media`` maps asset id (UUID) -> MediaInput."""
    if quality not in QUALITIES:
        raise RenderError("Qualidade de exportação desconhecida.")
    settings = settings or ExportSettings(quality=quality)
    try:
        resolved: ResolvedExport = resolve(
            settings, canvas_width=doc.canvas.width, canvas_height=doc.canvas.height,
            canvas_fps=doc.canvas.fps, aspect_ratio=doc.canvas.aspect_ratio,
        )
    except ValueError as exc:
        raise RenderError(str(exc)) from None
    total = doc.duration
    if total <= 0:
        raise RenderError("O projeto está vazio: adicione mídia ou texto à linha do tempo.")
    canvas = doc.canvas
    W, H, fps = canvas.width, canvas.height, canvas.fps

    args: list[str] = [ffmpeg, "-hide_banner", "-nostdin", "-y", "-protocol_whitelist", "file,pipe"]
    filters: list[str] = []
    audio_labels: list[str] = []
    text_images: list[tuple[TextClip, Path, int | None]] = []
    input_count = 0

    def add_input(*input_args: str) -> int:
        nonlocal input_count
        args.extend(input_args)
        input_count += 1
        return input_count - 1

    bg = canvas.background.lstrip("#")
    filters.append(f"color=c=0x{bg}:s={W}x{H}:r={_num(fps)}:d={_num(total)},format=yuv420p[base0]")
    current = "base0"
    layer = 0

    for track in doc.tracks:
        ordered = sorted(track.clips, key=lambda c: c.start)
        for transition in track.transitions:
            if transition.kind not in SUPPORTED_TRANSITIONS:
                raise RenderError(f"A transição “{transition.kind}” ainda não é suportada na exportação.")
        for clip, active in _expand_animated(ordered):
            visual = None  # (input label, natural width, natural height)
            if isinstance(clip, TextClip):
                if track.hidden:
                    continue
                png = text_dir / f"{clip.id}.png"
                text_images.append((clip, png, active))
                idx = add_input("-loop", "1", "-framerate", _num(fps), "-t", _num(clip.duration), "-i", str(png))
                # Natural size is known only after drawing; the PNG is drawn before running.
                visual = (f"{idx}:v", None, None)
            else:
                info = media.get(clip.asset_id)
                if info is None:
                    raise RenderError("O projeto usa um arquivo que não está mais na biblioteca.")
                assert isinstance(clip, MediaClip)
                source_span = clip.duration * clip.speed
                if clip.type == "image":
                    idx = add_input("-loop", "1", "-framerate", _num(fps), "-t", _num(clip.duration), "-i", str(info.path))
                else:
                    idx = add_input("-ss", _num(clip.source_in), "-t", _num(source_span), "-i", str(info.path))
                if clip.type in ("video", "image") and not track.hidden:
                    visual = (f"{idx}:v", info.width, info.height)
                wants_audio = (clip.type == "audio" or (clip.type == "video" and info.has_audio)) and not track.muted
                if wants_audio and clip.volume > 0:
                    chain = [f"[{idx}:a]asetpts=PTS-STARTPTS", *_atempo_chain(clip.speed)]
                    chain.append(f"volume={_num(clip.volume)}")
                    delay_ms = int(round(clip.start * 1000))
                    chain.append(f"adelay={delay_ms}:all=1")
                    label = f"a{len(audio_labels)}"
                    filters.append(",".join(chain) + f"[{label}]")
                    audio_labels.append(label)
            if visual is None:
                continue

            source, natural_w, natural_h = visual
            t = clip.transform
            steps = [f"[{source}]"]
            chain = []
            if isinstance(clip, MediaClip) and clip.type == "video":
                chain.append(f"setpts=(PTS-STARTPTS)/{_num(clip.speed)}")
            else:
                chain.append("setpts=PTS-STARTPTS")
            chain.append(f"fps={_num(fps)}")
            if isinstance(clip, TextClip):
                # Text PNGs are drawn at canvas pixels; only the user scale applies.
                if abs(t.scale - 1) > 1e-6:
                    chain.append(f"scale=w='max(2,trunc(iw*{_num(t.scale)}/2)*2)':h=-2")
            else:
                fit_w, fit_h = _fit(natural_w or W, natural_h or H, W, H)
                chain.append(f"scale={_even(fit_w * t.scale)}:{_even(fit_h * t.scale)}")
            chain.append("format=rgba")
            if isinstance(clip, MediaClip):
                a = clip.adjustments
                if abs(a.brightness) > 1e-6 or abs(a.contrast - 1) > 1e-6 or abs(a.saturation - 1) > 1e-6:
                    chain.append(f"eq=brightness={_num(a.brightness)}:contrast={_num(a.contrast)}:saturation={_num(a.saturation)}")
            if abs(t.rotation) > 1e-6:
                rad = f"{_num(t.rotation)}*PI/180"
                chain.append(f"rotate={rad}:c=none:ow=rotw({rad}):oh=roth({rad})")
            if t.opacity < 1 - 1e-6:
                chain.append(f"colorchannelmixer=aa={_num(t.opacity)}")
            for kind, start, duration in _fades(track, clip, ordered):
                if duration > 0:
                    chain.append(f"fade=t={kind}:st={_num(start)}:d={_num(duration)}:alpha=1")
            if isinstance(clip, TextClip) and clip.style.animation in POP_ANIMATIONS:
                # Grow from 70% to full size in POP_SECONDS (same curve as the editor preview).
                grow = f"min(1,{_num(1 - POP_FROM)}*t/{_num(POP_SECONDS)}+{_num(POP_FROM)})"
                chain.append(f"scale=w='max(2,trunc(iw*{grow}/2)*2)':h='max(2,trunc(ih*{grow}/2)*2)':eval=frame")
            chain.append(f"trim=duration={_num(clip.duration)}")
            chain.append(f"setpts=PTS+{_num(clip.start)}/TB")
            layer += 1
            filters.append(steps[0] + ",".join(chain) + f"[v{layer}]")
            cx, cy = t.x * W, t.y * H
            end = clip.start + clip.duration
            filters.append(
                f"[{current}][v{layer}]overlay=x={_num(cx)}-overlay_w/2:y={_num(cy)}-overlay_h/2"
                f":eof_action=pass:enable='between(t,{_num(clip.start)},{_num(end)})'[base{layer}]"
            )
            current = f"base{layer}"

    out_w, out_h = resolved.width, resolved.height
    final = [f"[{current}]"]
    tail = []
    if (out_w, out_h) != (W, H):
        tail.append(f"scale={out_w}:{out_h}")
    tail.append("format=yuv420p")
    filters.append(final[0] + ",".join(tail) + "[vout]")

    if audio_labels:
        mix_inputs = "".join(f"[{label}]" for label in audio_labels)
        filters.append(
            f"{mix_inputs}amix=inputs={len(audio_labels)}:normalize=0:dropout_transition=0,"
            f"apad,atrim=duration={_num(total)},aresample=48000[aout]"
        )
    else:
        filters.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={_num(total)}[aout]")

    if not resolved.audio:
        filters.append("[aout]anullsink")  # keep the graph valid; the file gets no audio stream
    args += ["-filter_complex", ";".join(filters), "-map", "[vout]"]
    if resolved.audio:
        args += ["-map", "[aout]"]
    args += output_args(resolved) + ["-t", _num(total), "-progress", "pipe:1", "-nostats", str(output)]
    return RenderPlan(args=args, duration=total, width=out_w, height=out_h, text_images=text_images, resolved=resolved)


def parse_progress(line: str, total: float) -> float | None:
    """Fraction done from an ``-progress`` line (``out_time_us=…``)."""
    if line.startswith(("out_time_us=", "out_time_ms=")):
        try:
            value = int(line.split("=", 1)[1])
        except ValueError:
            return None
        return max(0.0, min(1.0, value / 1_000_000 / total)) if total > 0 else None
    return None
