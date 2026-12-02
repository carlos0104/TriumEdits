"""Audio/visual analysis with FFmpeg filters only (no models, CPU, free).

- Silences: ``silencedetect``.
- Scene cuts: ``select='gt(scene,T)'`` + ``showinfo``.
- Energy: RMS loudness per window (``astats``), used to rank "strong" moments.
"""

from __future__ import annotations

import math
import re
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

WINDOW_SECONDS = 0.5


class AnalysisError(RuntimeError):
    pass


@dataclass
class Analysis:
    version: int = 1
    silences: list[tuple[float, float]] = field(default_factory=list)
    scenes: list[float] = field(default_factory=list)
    energy: list[float] = field(default_factory=list)  # 0–1 per WINDOW_SECONDS
    window: float = WINDOW_SECONDS

    def to_json(self) -> dict:
        data = asdict(self)
        data["silences"] = [[round(a, 3), round(b, 3)] for a, b in self.silences]
        data["scenes"] = [round(s, 3) for s in self.scenes]
        data["energy"] = [round(e, 3) for e in self.energy]
        return data


def _run(args: list[str], timeout: float) -> str:
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise AnalysisError("analysis timed out") from exc
    if proc.returncode != 0:
        raise AnalysisError(proc.stderr[-500:])
    return proc.stderr + proc.stdout


_SILENCE_START = re.compile(r"silence_start: (-?[\d.]+)")
_SILENCE_END = re.compile(r"silence_end: (-?[\d.]+)")


def parse_silences(log: str, duration: float) -> list[tuple[float, float]]:
    silences: list[tuple[float, float]] = []
    start: float | None = None
    for line in log.splitlines():
        if m := _SILENCE_START.search(line):
            start = max(0.0, float(m.group(1)))
        elif (m := _SILENCE_END.search(line)) and start is not None:
            silences.append((start, min(duration, float(m.group(1)))))
            start = None
    if start is not None:  # silence until the end of the file
        silences.append((start, duration))
    return silences


def detect_silences(path: Path, duration: float, *, noise_db: float = -35, min_silence: float = 0.5, ffmpeg: str = "ffmpeg") -> list[tuple[float, float]]:
    log = _run(
        [ffmpeg, "-hide_banner", "-nostdin", "-protocol_whitelist", "file", "-i", str(path), "-vn",
         "-af", f"silencedetect=noise={noise_db}dB:d={min_silence}", "-f", "null", "-"],
        timeout=max(120, duration * 2),
    )
    return parse_silences(log, duration)


_PTS_TIME = re.compile(r"pts_time:([\d.]+)")


def detect_scenes(path: Path, duration: float, *, threshold: float = 0.3, ffmpeg: str = "ffmpeg") -> list[float]:
    log = _run(
        [ffmpeg, "-hide_banner", "-nostdin", "-protocol_whitelist", "file", "-i", str(path), "-an",
         "-vf", f"scale=320:-2,select='gt(scene,{threshold})',showinfo", "-f", "null", "-"],
        timeout=max(120, duration * 3),
    )
    times = sorted({round(float(m.group(1)), 3) for m in _PTS_TIME.finditer(log)})
    return [t for t in times if 0 < t < duration]


_RMS = re.compile(r"lavfi\.astats\.Overall\.RMS_level=(-?[\w.]+)")


def parse_energy(log: str) -> list[float]:
    """RMS dBFS per window mapped to 0–1 (−60 dB or quieter = 0, 0 dB = 1)."""
    values = []
    for m in _RMS.finditer(log):
        raw = m.group(1)
        try:
            db = float(raw)
        except ValueError:
            db = -math.inf
        values.append(0.0 if not math.isfinite(db) else max(0.0, min(1.0, (db + 60) / 60)))
    return values


def measure_energy(path: Path, duration: float, *, ffmpeg: str = "ffmpeg") -> list[float]:
    samples = int(48000 * WINDOW_SECONDS)
    log = _run(
        [ffmpeg, "-hide_banner", "-nostdin", "-protocol_whitelist", "file", "-i", str(path), "-vn",
         "-af", f"aresample=48000,asetnsamples=n={samples}:p=0,astats=metadata=1:reset=1,"
                "ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-",
         "-f", "null", "-"],
        timeout=max(120, duration * 2),
    )
    return parse_energy(log)


def analyze(path: Path, *, kind: str, duration: float, has_audio: bool, ffmpeg: str = "ffmpeg") -> Analysis:
    result = Analysis()
    if has_audio:
        result.silences = detect_silences(path, duration, ffmpeg=ffmpeg)
        result.energy = measure_energy(path, duration, ffmpeg=ffmpeg)
    if kind == "video":
        result.scenes = detect_scenes(path, duration, ffmpeg=ffmpeg)
    return result


def best_moments(analysis: dict, duration: float, *, count: int, length: float) -> list[tuple[float, float]]:
    """Pick up to ``count`` non-overlapping windows of ``length`` seconds with the most
    audio energy, nudged to start at a nearby scene cut. Sorted by time.

    A heuristic, not "AI": louder, busier stretches score higher.
    """
    if duration <= 0 or count <= 0:
        return []
    length = min(length, duration)
    window = analysis.get("window", WINDOW_SECONDS)
    energy = analysis.get("energy") or []
    scenes = analysis.get("scenes") or []
    span = max(1, int(round(length / window)))
    candidates: list[tuple[float, float]] = []  # (score, start)
    if energy:
        prefix = [0.0]
        for e in energy:
            prefix.append(prefix[-1] + e)
        for i in range(0, max(1, len(energy) - span + 1)):
            j = min(len(energy), i + span)
            start = i * window
            cuts = sum(1 for s in scenes if start <= s < start + length)
            score = (prefix[j] - prefix[i]) / span + 0.03 * cuts
            candidates.append((score, start))
    else:
        step = max(window, length / 2)
        start = 0.0
        while start + length <= duration + 1e-6:
            cuts = sum(1 for s in scenes if start <= s < start + length)
            candidates.append((cuts, start))
            start += step
    candidates.sort(key=lambda c: (-c[0], c[1]))
    chosen: list[tuple[float, float]] = []
    for _, start in candidates:
        # Start on a scene cut when one is close, so the clip doesn't open mid-shot.
        near = [s for s in scenes if abs(s - start) <= 1.5 and s + length <= duration]
        if near:
            start = min(near, key=lambda s: abs(s - start))
        start = max(0.0, min(start, duration - length))
        end = start + length
        if all(end <= a or start >= b for a, b in chosen):
            chosen.append((round(start, 3), round(end, 3)))
        if len(chosen) == count:
            break
    return sorted(chosen)


def keep_ranges(silences: list[list[float]], start: float, end: float, *, padding: float = 0.15, min_keep: float = 0.3) -> list[tuple[float, float]]:
    """Ranges of [start, end] (source seconds) left after removing silences, keeping a
    little padding so words aren't clipped."""
    keep: list[tuple[float, float]] = []
    cursor = start
    for s_start, s_end in sorted(silences):
        a, b = s_start + padding, s_end - padding
        if b <= a or b <= start or a >= end:
            continue
        a, b = max(a, start), min(b, end)
        if a - cursor >= min_keep:
            keep.append((round(cursor, 3), round(a, 3)))
        cursor = max(cursor, b)
    if end - cursor >= min_keep:
        keep.append((round(cursor, 3), round(end, 3)))
    return keep
