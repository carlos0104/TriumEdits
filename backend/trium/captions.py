"""Captions: group transcript words into short lines and write SRT/VTT."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    text: str
    word_starts: tuple[float, ...] = ()  # absolute start of each word, for animated captions


def group_words(words: list[dict], *, max_words: int = 4, max_chars: int = 28, max_gap: float = 0.6) -> list[Cue]:
    """Short lines suit vertical video: a few words each, broken at pauses and punctuation."""
    cues: list[Cue] = []
    current: list[dict] = []

    def flush() -> None:
        if current:
            text = " ".join(w["text"].strip() for w in current).strip()
            if text:
                starts = tuple(round(w["start"], 3) for w in current if w["text"].strip())
                cues.append(Cue(round(current[0]["start"], 3), round(current[-1]["end"], 3), text, starts))
            current.clear()

    for word in words:
        text = word["text"].strip()
        if not text:
            continue
        if current:
            joined = len(" ".join(w["text"].strip() for w in current)) + 1 + len(text)
            if word["start"] - current[-1]["end"] > max_gap or len(current) >= max_words or joined > max_chars:
                flush()
        current.append(word)
        if text[-1] in ".!?…":
            flush()
    flush()
    # Never let one cue overlap the next.
    fixed: list[Cue] = []
    for i, cue in enumerate(cues):
        end = min(cue.end, cues[i + 1].start) if i + 1 < len(cues) else cue.end
        if end - cue.start >= 0.05:
            fixed.append(Cue(cue.start, round(end, 3), cue.text, cue.word_starts))
    return fixed


def _stamp(seconds: float, sep: str) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    h, rest = divmod(ms, 3_600_000)
    m, rest = divmod(rest, 60_000)
    s, ms = divmod(rest, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def to_srt(cues: list[Cue]) -> str:
    blocks = [f"{i}\n{_stamp(c.start, ',')} --> {_stamp(c.end, ',')}\n{c.text}\n" for i, c in enumerate(cues, 1)]
    return "\n".join(blocks)


def to_vtt(cues: list[Cue]) -> str:
    blocks = [f"{_stamp(c.start, '.')} --> {_stamp(c.end, '.')}\n{c.text}\n" for c in cues]
    return "WEBVTT\n\n" + "\n".join(blocks)
