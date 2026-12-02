// Project document (schema v1), mirrored from backend/trium/project_format.py,
// plus pure editing operations. Every operation returns a new document and
// never produces overlapping clips on a track (the API would reject it).

import type { AspectRatio } from "../api";

export type Transform = { x: number; y: number; scale: number; rotation: number; opacity: number };
export type Adjustments = { brightness: number; contrast: number; saturation: number };
export type TextStyle = {
  font_family: string;
  font_size: number;
  color: string;
  background: string | null;
  bold: boolean;
  align: "left" | "center" | "right";
  /** Animated captions. Optional because documents saved before Phase 15 don't have them. */
  animation?: TextAnimation;
  highlight?: string;
  outline?: boolean;
};
export type TextAnimation = "none" | "karaoke" | "word" | "pop";

type ClipBase = { id: string; start: number; duration: number };

export type MediaClip = ClipBase & {
  type: "video" | "image" | "audio";
  asset_id: string;
  source_in: number;
  speed: number;
  volume: number;
  transform: Transform;
  adjustments: Adjustments;
  filters: string[];
};

export type TextClip = ClipBase & {
  type: "text";
  text: string;
  style: TextStyle;
  transform: Transform;
  /** When each word starts, in seconds from the clip start (from the transcript). */
  word_starts?: number[] | null;
};

export type Clip = MediaClip | TextClip;
export type TransitionKind = "fade" | "crossfade" | "slide_left" | "slide_up" | "zoom";
export type Transition = { kind: TransitionKind; after_clip_id: string; duration: number };
export type TrackKind = "video" | "overlay" | "audio" | "text" | "captions";

export type Track = {
  id: string;
  kind: TrackKind;
  name: string;
  muted: boolean;
  locked: boolean;
  hidden: boolean;
  clips: Clip[];
  transitions: Transition[];
};

export type Canvas = { aspect_ratio: AspectRatio; width: number; height: number; fps: number; background: string };
export type Doc = { schema_version: 1; canvas: Canvas; tracks: Track[] };

export type AssetInfo = { id: string; kind: "video" | "image" | "audio" | string; duration_seconds: number | null; title: string };

export const EPS = 1e-6;
export const MIN_CLIP = 0.1;
export const DEFAULT_IMAGE_SECONDS = 5;
export const DEFAULT_TEXT_SECONDS = 3;

export const defaultTransform = (): Transform => ({ x: 0.5, y: 0.5, scale: 1, rotation: 0, opacity: 1 });
export const defaultAdjustments = (): Adjustments => ({ brightness: 0, contrast: 1, saturation: 1 });
export const defaultTextStyle = (): TextStyle => ({
  font_family: "Inter",
  font_size: 72,
  color: "#FFFFFF",
  background: null,
  bold: true,
  align: "center",
  animation: "none",
  highlight: "#FACC15",
  outline: false,
});

/** Reels-style captions: big bold words with an outline, the spoken word in yellow. Same as CAPTION_STYLE in automation.py. */
export const captionStyle = (): TextStyle => ({ ...defaultTextStyle(), font_size: 80, animation: "karaoke", outline: true });

export const POP_FROM = 0.7;
export const POP_SECONDS = 0.12;

/** Pop-in scale at `local` seconds into a piece (same curve as the export). */
export const popScale = (local: number) => Math.min(1, POP_FROM + ((1 - POP_FROM) * Math.max(0, local)) / POP_SECONDS);

/**
 * [word, start, end] relative to the clip. Mirrors TextClip.word_spans() in project_format.py:
 * transcript timing while it still matches the text, otherwise the duration spread by word length.
 */
export function wordSpans(clip: Pick<TextClip, "text" | "duration" | "word_starts">): [string, number, number][] {
  const tokens = clip.text.split(/\s+/).filter(Boolean);
  if (!tokens.length) return [];
  const total = clip.duration;
  let starts = clip.word_starts ?? null;
  if (!starts || starts.length !== tokens.length) {
    const weights = tokens.map((t) => t.length + 2);
    const whole = weights.reduce((a, b) => a + b, 0);
    let acc = 0;
    starts = weights.map((w) => {
      const s = (total * acc) / whole;
      acc += w;
      return s;
    });
  }
  const clamped = starts.map((s) => Math.min(Math.max(0, s), total));
  clamped[0] = 0;
  const spans: [string, number, number][] = [];
  tokens.forEach((token, i) => {
    const start = Math.max(clamped[i], spans.length ? spans[spans.length - 1][2] : 0);
    const end = i + 1 === tokens.length ? total : Math.min(total, Math.max(start, clamped[i + 1]));
    spans.push([token, start, end]);
  });
  return spans;
}

/** Index of the word being spoken `local` seconds into the clip. */
export function activeWord(spans: [string, number, number][], local: number): number {
  for (let i = spans.length - 1; i >= 0; i--) if (local >= spans[i][1]) return i;
  return 0;
}

let counter = 0;
export function newId(prefix = "c"): string {
  counter += 1;
  const random = Math.random().toString(36).slice(2, 8);
  return `${prefix}-${Date.now().toString(36)}${counter.toString(36)}${random}`.slice(0, 64);
}

export const round = (n: number) => Math.round(n * 1000) / 1000;
export const clipEnd = (c: Clip) => c.start + c.duration;

export function docDuration(doc: Doc): number {
  let end = 0;
  for (const t of doc.tracks) for (const c of t.clips) end = Math.max(end, clipEnd(c));
  return end;
}

export function findClip(doc: Doc, clipId: string): { track: Track; clip: Clip } | null {
  for (const track of doc.tracks) {
    const clip = track.clips.find((c) => c.id === clipId);
    if (clip) return { track, clip };
  }
  return null;
}

/** Which clip types a track accepts. */
export function accepts(track: Track, type: Clip["type"]): boolean {
  switch (track.kind) {
    case "video":
    case "overlay":
      return type === "video" || type === "image";
    case "audio":
      return type === "audio";
    case "text":
    case "captions":
      return type === "text";
  }
}

/** Longest a media clip may last from `sourceIn`, given the file length and speed. */
export function maxDuration(clip: Clip, asset: AssetInfo | undefined, sourceIn = (clip as MediaClip).source_in): number {
  if (clip.type === "text" || clip.type === "image" || !asset?.duration_seconds) return Infinity;
  return Math.max(0, (asset.duration_seconds - sourceIn) / clip.speed);
}

function sorted(clips: Clip[]): Clip[] {
  return [...clips].sort((a, b) => a.start - b.start);
}

/** Free intervals of a track, ignoring `exceptId`. */
function gaps(track: Track, exceptId?: string): [number, number][] {
  const out: [number, number][] = [];
  let cursor = 0;
  for (const c of sorted(track.clips.filter((c) => c.id !== exceptId))) {
    if (c.start > cursor + EPS) out.push([cursor, c.start]);
    cursor = Math.max(cursor, clipEnd(c));
  }
  out.push([cursor, Infinity]);
  return out;
}

/**
 * Nearest start ≥ 0 where a clip of `duration` fits on the track, preferring `wanted`.
 * Looks both ways and picks the closest valid position.
 */
export function nearestFreeStart(track: Track, wanted: number, duration: number, exceptId?: string): number {
  let best = Infinity;
  let bestDistance = Infinity;
  for (const [from, to] of gaps(track, exceptId)) {
    if (to - from + EPS < duration) continue;
    const candidate = Math.min(Math.max(wanted, from), to - duration);
    const distance = Math.abs(candidate - wanted);
    if (distance < bestDistance) {
      best = candidate;
      bestDistance = distance;
    }
  }
  return round(Math.max(0, best));
}

function mapTrack(doc: Doc, trackId: string, fn: (t: Track) => Track): Doc {
  return { ...doc, tracks: doc.tracks.map((t) => (t.id === trackId ? fn(t) : t)) };
}

function mapClip(doc: Doc, clipId: string, fn: (c: Clip) => Clip): Doc {
  return {
    ...doc,
    tracks: doc.tracks.map((t) =>
      t.clips.some((c) => c.id === clipId) ? { ...t, clips: t.clips.map((c) => (c.id === clipId ? fn(c) : c)) } : t,
    ),
  };
}

export function trackEnd(track: Track): number {
  return track.clips.reduce((end, c) => Math.max(end, clipEnd(c)), 0);
}

/** First track that accepts the type, preferring `preferredId`. */
export function targetTrack(doc: Doc, type: Clip["type"], preferredId?: string): Track | undefined {
  const preferred = doc.tracks.find((t) => t.id === preferredId);
  if (preferred && accepts(preferred, type) && !preferred.locked) return preferred;
  return doc.tracks.find((t) => accepts(t, type) && !t.locked);
}

export function addMediaClip(
  doc: Doc,
  asset: AssetInfo,
  opts: { trackId?: string; at?: number } = {},
): { doc: Doc; clipId: string } | null {
  const type = asset.kind as MediaClip["type"];
  if (type !== "video" && type !== "image" && type !== "audio") return null;
  const track = targetTrack(doc, type, opts.trackId);
  if (!track) return null;
  const duration = round(type === "image" ? DEFAULT_IMAGE_SECONDS : Math.max(MIN_CLIP, asset.duration_seconds ?? DEFAULT_IMAGE_SECONDS));
  const start = nearestFreeStart(track, opts.at ?? trackEnd(track), duration);
  const clip: MediaClip = {
    id: newId(),
    type,
    asset_id: asset.id,
    start,
    duration,
    source_in: 0,
    speed: 1,
    volume: 1,
    transform: defaultTransform(),
    adjustments: defaultAdjustments(),
    filters: [],
  };
  return { doc: mapTrack(doc, track.id, (t) => ({ ...t, clips: sorted([...t.clips, clip]) })), clipId: clip.id };
}

export function addTextClip(doc: Doc, text: string, opts: { trackId?: string; at?: number } = {}) {
  const track = targetTrack(doc, "text", opts.trackId);
  if (!track) return null;
  const start = nearestFreeStart(track, opts.at ?? 0, DEFAULT_TEXT_SECONDS);
  const clip: TextClip = {
    id: newId("t"),
    type: "text",
    text,
    start,
    duration: DEFAULT_TEXT_SECONDS,
    style: defaultTextStyle(),
    transform: { ...defaultTransform(), y: 0.8 },
  };
  return { doc: mapTrack(doc, track.id, (t) => ({ ...t, clips: sorted([...t.clips, clip]) })), clipId: clip.id };
}

/** Move a clip in time and optionally to another compatible track. Lands on the nearest free spot. */
export function moveClip(doc: Doc, clipId: string, wantedStart: number, toTrackId?: string): Doc {
  const found = findClip(doc, clipId);
  if (!found || found.track.locked) return doc;
  const { track, clip } = found;
  const target = toTrackId ? doc.tracks.find((t) => t.id === toTrackId) : track;
  if (!target || target.locked || !accepts(target, clip.type)) return moveClip(doc, clipId, wantedStart);
  const start = nearestFreeStart(target, Math.max(0, wantedStart), clip.duration, clipId);
  if (!Number.isFinite(start)) return doc;
  const moved = { ...clip, start };
  if (target.id === track.id) return mapClip(doc, clipId, () => moved);
  const withoutSource = removeClip(doc, clipId);
  return mapTrack(withoutSource, target.id, (t) => ({ ...t, clips: sorted([...t.clips, moved]) }));
}

/** Drag one edge of a clip to `time`, keeping the other edge fixed. */
export function trimClip(doc: Doc, clipId: string, edge: "start" | "end", time: number, asset?: AssetInfo): Doc {
  const found = findClip(doc, clipId);
  if (!found || found.track.locked) return doc;
  const { track, clip } = found;
  const others = track.clips.filter((c) => c.id !== clipId);
  if (edge === "end") {
    const nextStart = Math.min(...others.filter((c) => c.start >= clip.start + EPS).map((c) => c.start), Infinity);
    const limit = Math.min(nextStart - clip.start, maxDuration(clip, asset));
    const duration = round(Math.min(Math.max(MIN_CLIP, time - clip.start), limit));
    return mapClip(doc, clipId, (c) => ({ ...c, duration }));
  }
  const end = clipEnd(clip);
  const prevEnd = Math.max(...others.filter((c) => clipEnd(c) <= clip.start + EPS).map(clipEnd), 0);
  let start = Math.min(Math.max(time, prevEnd), end - MIN_CLIP);
  if (clip.type === "video" || clip.type === "audio") {
    // Can't reveal footage before the file starts.
    const earliest = clip.start - clip.source_in / clip.speed;
    start = Math.max(start, earliest);
  }
  start = round(start);
  return mapClip(doc, clipId, (c) => {
    const shift = start - c.start;
    const updated = { ...c, start, duration: round(end - start) };
    if (c.type !== "text" && c.type !== "image") (updated as MediaClip).source_in = round(Math.max(0, c.source_in + shift * c.speed));
    if (c.type === "text") return shiftWords(updated as TextClip, shift);
    return updated;
  });
}

/** Keep caption word timing in step when the start of a text clip moves by `by` seconds. */
function shiftWords(clip: TextClip, by: number): TextClip {
  if (!clip.word_starts) return clip;
  return { ...clip, word_starts: clip.word_starts.map((s) => round(Math.max(0, s - by))) };
}

/** Cut a clip in two at `time` (timeline seconds). */
export function splitClip(doc: Doc, clipId: string, time: number): { doc: Doc; rightId: string } | null {
  const found = findClip(doc, clipId);
  if (!found || found.track.locked) return null;
  const { clip } = found;
  if (time <= clip.start + MIN_CLIP - EPS || time >= clipEnd(clip) - MIN_CLIP + EPS) return null;
  const leftDuration = round(time - clip.start);
  const right = { ...clip, id: newId(), start: round(time), duration: round(clip.duration - leftDuration) } as Clip;
  if (right.type !== "text" && right.type !== "image") {
    (right as MediaClip).source_in = round((clip as MediaClip).source_in + leftDuration * (clip as MediaClip).speed);
  }
  const rightClip = right.type === "text" ? shiftWords(right, leftDuration) : right;
  const updated = mapTrack(doc, found.track.id, (t) => ({
    ...t,
    clips: sorted([...t.clips.map((c) => (c.id === clipId ? { ...c, duration: leftDuration } : c)), rightClip]),
    // A transition after the original clip now follows the right half.
    transitions: t.transitions.map((tr) => (tr.after_clip_id === clipId ? { ...tr, after_clip_id: right.id } : tr)),
  }));
  return { doc: updated, rightId: right.id };
}

export function removeClip(doc: Doc, clipId: string): Doc {
  return {
    ...doc,
    tracks: doc.tracks.map((t) => ({
      ...t,
      clips: t.clips.filter((c) => c.id !== clipId),
      transitions: t.transitions.filter((tr) => tr.after_clip_id !== clipId),
    })),
  };
}

export function updateClip(doc: Doc, clipId: string, patch: Partial<MediaClip> | Partial<TextClip>, asset?: AssetInfo): Doc {
  const found = findClip(doc, clipId);
  if (!found || found.track.locked) return doc;
  let next = mapClip(doc, clipId, (c) => ({ ...c, ...patch }) as Clip);
  // A faster speed shortens the clip; a slower one may need room it doesn't have.
  if ("speed" in patch && found.clip.type !== "text" && found.clip.type !== "image") {
    const old = found.clip as MediaClip;
    const sourceSpan = old.duration * old.speed;
    const wanted = round(sourceSpan / (patch.speed as number));
    next = mapClip(next, clipId, (c) => ({ ...c, duration: Math.max(MIN_CLIP, wanted) }));
    next = trimClip(next, clipId, "end", old.start + wanted, asset);
  }
  return next;
}

export function setTransition(doc: Doc, afterClipId: string, transition: { kind: TransitionKind; duration: number } | null): Doc {
  const found = findClip(doc, afterClipId);
  if (!found) return doc;
  return mapTrack(doc, found.track.id, (t) => ({
    ...t,
    transitions: [
      ...t.transitions.filter((tr) => tr.after_clip_id !== afterClipId),
      ...(transition ? [{ ...transition, after_clip_id: afterClipId }] : []),
    ],
  }));
}

export function updateTrack(doc: Doc, trackId: string, patch: Partial<Pick<Track, "muted" | "locked" | "hidden" | "name">>): Doc {
  return mapTrack(doc, trackId, (t) => ({ ...t, ...patch }));
}

/** Clips visible at `time`, bottom layer first (track order is layer order). */
export function activeClips(doc: Doc, time: number): { track: Track; clip: Clip }[] {
  const out: { track: Track; clip: Clip }[] = [];
  for (const track of doc.tracks) {
    for (const clip of track.clips) if (time >= clip.start - EPS && time < clipEnd(clip) - EPS) out.push({ track, clip });
  }
  return out;
}

/** Edges other clips and the playhead offer for snapping. */
export function snapPoints(doc: Doc, exceptId: string | null, playhead: number): number[] {
  const points = [0, playhead];
  for (const t of doc.tracks) for (const c of t.clips) if (c.id !== exceptId) points.push(c.start, clipEnd(c));
  return points;
}

export function snap(value: number, points: number[], tolerance: number): number {
  let best = value;
  let bestDistance = tolerance;
  for (const p of points) {
    const d = Math.abs(p - value);
    if (d < bestDistance) {
      best = p;
      bestDistance = d;
    }
  }
  return best;
}

/** Opacity multiplier from a "fade" transition (dip to black around the cut). */
export function transitionOpacity(track: Track, clip: Clip, time: number): number {
  let factor = 1;
  const out = track.transitions.find((tr) => tr.after_clip_id === clip.id);
  if (out && out.kind === "fade") {
    const half = out.duration / 2;
    const remaining = clipEnd(clip) - time;
    if (remaining < half) factor = Math.min(factor, Math.max(0, remaining / half));
  }
  const ordered = sorted(track.clips);
  const index = ordered.findIndex((c) => c.id === clip.id);
  const previous = index > 0 ? ordered[index - 1] : null;
  const incoming = previous && track.transitions.find((tr) => tr.after_clip_id === previous.id);
  if (incoming && incoming.kind === "fade" && Math.abs(clipEnd(previous!) - clip.start) < 0.05) {
    const half = incoming.duration / 2;
    const elapsed = time - clip.start;
    if (elapsed < half) factor = Math.min(factor, Math.max(0, elapsed / half));
  }
  return factor;
}

// --- automation helpers (mirror backend/trium/media/analysis.py and captions.py) ---

/** Source ranges of [start, end] left after removing silences, with padding so words aren't clipped. */
export function keepRanges(silences: [number, number][], start: number, end: number, padding = 0.15, minKeep = 0.3): [number, number][] {
  const keep: [number, number][] = [];
  let cursor = start;
  for (const [sStart, sEnd] of [...silences].sort((a, b) => a[0] - b[0])) {
    let a = sStart + padding;
    let b = sEnd - padding;
    if (b <= a || b <= start || a >= end) continue;
    a = Math.max(a, start);
    b = Math.min(b, end);
    if (a - cursor >= minKeep) keep.push([round(cursor), round(a)]);
    cursor = Math.max(cursor, b);
  }
  if (end - cursor >= minKeep) keep.push([round(cursor), round(end)]);
  return keep;
}

/**
 * Replace a media clip by the pieces that aren't silent, back to back, and pull the
 * rest of its track earlier by the time removed. Returns null when nothing changes.
 */
export function removeSilences(doc: Doc, clipId: string, silences: [number, number][]): { doc: Doc; removed: number } | null {
  const found = findClip(doc, clipId);
  if (!found || found.track.locked || found.clip.type === "text" || found.clip.type === "image") return null;
  const clip = found.clip as MediaClip;
  const sourceEnd = clip.source_in + clip.duration * clip.speed;
  const ranges = keepRanges(silences, clip.source_in, sourceEnd);
  const keptSource = ranges.reduce((sum, [a, b]) => sum + (b - a), 0);
  const removed = round(clip.duration - keptSource / clip.speed);
  if (ranges.length === 0 || removed < 0.05) return null;
  let cursor = clip.start;
  const pieces: Clip[] = ranges.map(([a, b], i) => {
    const duration = round((b - a) / clip.speed);
    const piece: MediaClip = { ...clip, id: i === 0 ? clip.id : newId(), start: round(cursor), duration, source_in: a };
    cursor += duration;
    return piece;
  });
  const end = clipEnd(clip);
  const updated = mapTrack(doc, found.track.id, (t) => ({
    ...t,
    clips: sorted([
      ...t.clips.filter((c) => c.id !== clipId).map((c) => (c.start >= end - EPS ? { ...c, start: round(c.start - removed) } : c)),
      ...pieces,
    ]),
    transitions: t.transitions.map((tr) => (tr.after_clip_id === clipId ? { ...tr, after_clip_id: pieces[pieces.length - 1].id } : tr)),
  }));
  return { doc: updated, removed };
}

export type Word = { start: number; end: number; text: string };

export type Cue = Word & { starts: number[] };

export function groupWords(words: Word[], maxWords = 4, maxChars = 28, maxGap = 0.6): Cue[] {
  const cues: Cue[] = [];
  let current: Word[] = [];
  const flush = () => {
    const text = current.map((w) => w.text.trim()).join(" ").trim();
    if (text) cues.push({ start: current[0].start, end: current[current.length - 1].end, text, starts: current.map((w) => w.start) });
    current = [];
  };
  for (const word of words) {
    const text = word.text.trim();
    if (!text) continue;
    if (current.length) {
      const joined = current.map((w) => w.text.trim()).join(" ").length + 1 + text.length;
      if (word.start - current[current.length - 1].end > maxGap || current.length >= maxWords || joined > maxChars) flush();
    }
    current.push(word);
    if (".!?…".includes(text[text.length - 1])) flush();
  }
  flush();
  return cues.map((c, i) => ({ ...c, end: i + 1 < cues.length ? Math.min(c.end, cues[i + 1].start) : c.end })).filter((c) => c.end - c.start >= 0.05);
}

/** Caption clips for what a media clip plays, placed on the captions track (replacing captions in that span). */
export function addCaptions(doc: Doc, clipId: string, words: Word[]): { doc: Doc; count: number } | null {
  const found = findClip(doc, clipId);
  const track = doc.tracks.find((t) => t.kind === "captions" && !t.locked);
  if (!found || !track || found.clip.type === "text" || found.clip.type === "image") return null;
  const clip = found.clip as MediaClip;
  const sourceEnd = clip.source_in + clip.duration * clip.speed;
  const toTimeline = (s: number) => clip.start + (s - clip.source_in) / clip.speed;
  const inside = words.filter((w) => w.start >= clip.source_in - 0.05 && w.end <= sourceEnd + 0.05);
  const start = clip.start;
  const end = clipEnd(clip);
  const captions: TextClip[] = groupWords(inside)
    .map((cue) => {
      const a = Math.max(start, toTimeline(cue.start));
      const b = Math.min(end, toTimeline(cue.end));
      return {
        id: newId("cap"),
        type: "text" as const,
        text: cue.text,
        start: round(a),
        duration: round(b - a),
        style: captionStyle(),
        transform: { ...defaultTransform(), y: 0.72 },
        word_starts: cue.starts.map((s) => round(Math.max(0, toTimeline(s) - a))),
      };
    })
    .filter((c) => c.duration >= 0.05);
  if (!captions.length) return null;
  const updated = mapTrack(doc, track.id, (t) => ({
    ...t,
    clips: sorted([...t.clips.filter((c) => clipEnd(c) <= start + EPS || c.start >= end - EPS), ...captions]),
  }));
  return { doc: updated, count: captions.length };
}
