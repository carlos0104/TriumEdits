"""Editable project document (schema version 1).

A project never contains media bytes, only references to library assets plus
in/out points, so editing is non-destructive. Every save becomes an immutable
row in ``project_revisions``; undo/redo and history read those revisions.
Times are in seconds on the project timeline.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = 1

AspectRatio = Literal["9:16", "1:1", "4:5", "16:9"]

ASPECT_SIZES: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
    "16:9": (1920, 1080),
}

Seconds = Annotated[float, Field(ge=0)]
Unit = Annotated[float, Field(ge=0, le=1)]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Transform(_Model):
    x: float = 0.5  # centre, as a fraction of the canvas
    y: float = 0.5
    scale: float = Field(default=1.0, gt=0, le=20)
    rotation: float = 0.0
    opacity: Unit = 1.0


class Adjustments(_Model):
    brightness: float = Field(default=0.0, ge=-1, le=1)
    contrast: float = Field(default=1.0, ge=0, le=3)
    saturation: float = Field(default=1.0, ge=0, le=3)


class TextStyle(_Model):
    font_family: str = "Inter"
    font_size: float = Field(default=64, gt=0, le=1000)
    color: str = Field(default="#FFFFFF", pattern=r"^#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?$")
    background: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?$")
    bold: bool = False
    align: Literal["left", "center", "right"] = "center"
    # Animated captions (Reels style). "karaoke" colours the word being spoken, "word" shows one word
    # at a time with a pop, "pop" makes the whole text pop in.
    animation: Literal["none", "karaoke", "word", "pop"] = "none"
    highlight: str = Field(default="#FACC15", pattern=r"^#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?$")
    outline: bool = False


class _ClipBase(_Model):
    id: str = Field(min_length=1, max_length=64)
    start: Seconds  # position on the timeline
    duration: float = Field(gt=0)

    @property
    def end(self) -> float:
        return self.start + self.duration


class MediaClip(_ClipBase):
    type: Literal["video", "image", "audio"]
    asset_id: uuid.UUID
    source_in: Seconds = 0.0  # offset inside the original file
    speed: float = Field(default=1.0, gt=0, le=16)
    volume: float = Field(default=1.0, ge=0, le=4)
    transform: Transform = Field(default_factory=Transform)
    adjustments: Adjustments = Field(default_factory=Adjustments)
    filters: list[str] = Field(default_factory=list)


class TextClip(_ClipBase):
    type: Literal["text"]
    text: str = Field(max_length=5000)
    style: TextStyle = Field(default_factory=TextStyle)
    transform: Transform = Field(default_factory=Transform)
    # When each word starts, in seconds from the clip start (from the transcript). Optional.
    word_starts: list[Annotated[float, Field(ge=0)]] | None = Field(default=None, max_length=1000)

    def word_spans(self) -> list[tuple[str, float, float]]:
        """(word, start, end) relative to the clip. Mirrors wordSpans() in web/src/editor/document.ts.

        Uses the transcript timing when it still matches the text; otherwise (text edited, no
        transcript) spreads the clip duration over the words by their length.
        """
        tokens = self.text.split()
        if not tokens:
            return []
        n, total = len(tokens), self.duration
        starts = self.word_starts
        if starts is None or len(starts) != n:
            weights = [len(t) + 2 for t in tokens]
            whole = sum(weights)
            starts, acc = [], 0.0
            for w in weights:
                starts.append(total * acc / whole)
                acc += w
        starts = [min(max(0.0, s), total) for s in starts]
        starts[0] = 0.0
        spans = []
        for i, token in enumerate(tokens):
            start = max(starts[i], spans[-1][2] if spans else 0.0)
            end = total if i + 1 == n else min(total, max(start, starts[i + 1]))
            spans.append((token, round(start, 4), round(end, 4)))
        return spans


Clip = Annotated[MediaClip | TextClip, Field(discriminator="type")]


class Transition(_Model):
    kind: Literal["fade", "crossfade", "slide_left", "slide_up", "zoom"]
    after_clip_id: str
    duration: float = Field(gt=0, le=5)


class Track(_Model):
    id: str = Field(min_length=1, max_length=64)
    kind: Literal["video", "overlay", "audio", "text", "captions"]
    name: str = ""
    muted: bool = False
    locked: bool = False
    hidden: bool = False
    clips: list[Clip] = Field(default_factory=list)
    transitions: list[Transition] = Field(default_factory=list)

    @model_validator(mode="after")
    def _clips_do_not_overlap(self) -> Track:
        ordered = sorted(self.clips, key=lambda c: c.start)
        for previous, current in zip(ordered, ordered[1:]):
            if current.start < previous.end - 1e-6:
                raise ValueError(f"clips {previous.id} and {current.id} overlap on track {self.id}")
        clip_ids = {c.id for c in self.clips}
        for transition in self.transitions:
            if transition.after_clip_id not in clip_ids:
                raise ValueError(f"transition refers to unknown clip {transition.after_clip_id}")
        return self


class Canvas(_Model):
    aspect_ratio: AspectRatio = "9:16"
    width: int = Field(default=1080, gt=0, le=7680)
    height: int = Field(default=1920, gt=0, le=7680)
    fps: float = Field(default=30, gt=0, le=120)
    background: str = Field(default="#000000", pattern=r"^#[0-9A-Fa-f]{6}$")


class ProjectDocument(_Model):
    schema_version: Literal[1] = SCHEMA_VERSION
    canvas: Canvas = Field(default_factory=Canvas)
    tracks: list[Track] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_ids(self) -> ProjectDocument:
        track_ids = [t.id for t in self.tracks]
        if len(track_ids) != len(set(track_ids)):
            raise ValueError("track ids must be unique")
        clip_ids = [c.id for t in self.tracks for c in t.clips]
        if len(clip_ids) != len(set(clip_ids)):
            raise ValueError("clip ids must be unique across the project")
        return self

    @property
    def duration(self) -> float:
        return max((c.end for t in self.tracks for c in t.clips), default=0.0)

    def asset_ids(self) -> set[uuid.UUID]:
        """Assets the project uses; kept in sync with ``project_assets``."""
        return {c.asset_id for t in self.tracks for c in t.clips if isinstance(c, MediaClip)}


def new_document(aspect_ratio: AspectRatio = "9:16", fps: float = 30) -> ProjectDocument:
    width, height = ASPECT_SIZES[aspect_ratio]
    return ProjectDocument(
        canvas=Canvas(aspect_ratio=aspect_ratio, width=width, height=height, fps=fps),
        tracks=[
            Track(id="video-1", kind="video", name="Vídeo"),
            Track(id="overlay-1", kind="overlay", name="Sobreposição"),
            Track(id="audio-1", kind="audio", name="Áudio"),
            Track(id="captions-1", kind="captions", name="Legendas"),
        ],
    )
