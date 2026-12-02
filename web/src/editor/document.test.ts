import { describe, expect, it } from "vitest";
import {
  addMediaClip,
  addTextClip,
  activeClips,
  docDuration,
  moveClip,
  removeClip,
  setTransition,
  snap,
  splitClip,
  transitionOpacity,
  trimClip,
  updateClip,
  type Doc,
  type MediaClip,
} from "./document";
import { historyReducer } from "./history";

const VIDEO = { id: "v", kind: "video", duration_seconds: 10, title: "praia" };
const IMAGE = { id: "i", kind: "image", duration_seconds: null, title: "logo" };
const AUDIO = { id: "a", kind: "audio", duration_seconds: 30, title: "música" };

function emptyDoc(): Doc {
  const track = (id: string, kind: Doc["tracks"][number]["kind"]) => ({ id, kind, name: id, muted: false, locked: false, hidden: false, clips: [], transitions: [] });
  return {
    schema_version: 1,
    canvas: { aspect_ratio: "9:16", width: 1080, height: 1920, fps: 30, background: "#000000" },
    tracks: [track("video-1", "video"), track("overlay-1", "overlay"), track("audio-1", "audio"), track("captions-1", "captions")],
  };
}

const clips = (doc: Doc, trackId: string) => doc.tracks.find((t) => t.id === trackId)!.clips;

function noOverlaps(doc: Doc) {
  for (const t of doc.tracks) {
    const c = [...t.clips].sort((a, b) => a.start - b.start);
    for (let i = 1; i < c.length; i++) expect(c[i].start).toBeGreaterThanOrEqual(c[i - 1].start + c[i - 1].duration - 1e-6);
  }
}

describe("adding clips", () => {
  it("appends media to the right kind of track", () => {
    let doc = addMediaClip(emptyDoc(), VIDEO)!.doc;
    doc = addMediaClip(doc, IMAGE)!.doc;
    doc = addMediaClip(doc, AUDIO)!.doc;
    expect(clips(doc, "video-1").map((c) => [c.start, c.duration])).toEqual([[0, 10], [10, 5]]);
    expect(clips(doc, "audio-1")).toHaveLength(1);
    expect(docDuration(doc)).toBe(30);
  });

  it("places a clip in the nearest free gap", () => {
    let doc = addMediaClip(emptyDoc(), IMAGE, { at: 0 })!.doc; // 0–5
    doc = addMediaClip(doc, IMAGE, { at: 12 })!.doc; // 12–17
    doc = addMediaClip(doc, IMAGE, { at: 3 })!.doc; // 5–10 fits the gap
    expect(clips(doc, "video-1").map((c) => c.start)).toEqual([0, 5, 12]);
    noOverlaps(doc);
  });

  it("adds text on the captions track", () => {
    const result = addTextClip(emptyDoc(), "Olá", { at: 2 })!;
    expect(clips(result.doc, "captions-1")[0]).toMatchObject({ type: "text", text: "Olá", start: 2 });
  });
});

describe("editing", () => {
  it("moves without overlapping and refuses incompatible tracks", () => {
    let doc = addMediaClip(emptyDoc(), IMAGE)!.doc;
    const second = addMediaClip(doc, IMAGE)!;
    doc = moveClip(second.doc, second.clipId, 2); // would overlap 0–5
    expect(clips(doc, "video-1").find((c) => c.id === second.clipId)!.start).toBe(5);
    doc = moveClip(doc, second.clipId, 0, "audio-1"); // image can't go to audio
    expect(clips(doc, "audio-1")).toHaveLength(0);
    doc = moveClip(doc, second.clipId, 1, "overlay-1");
    expect(clips(doc, "overlay-1")[0].start).toBe(1);
    noOverlaps(doc);
  });

  it("trims the start and moves source_in, never before the file starts", () => {
    const { doc, clipId } = addMediaClip(emptyDoc(), VIDEO)!;
    let next = trimClip(doc, clipId, "start", 3, VIDEO);
    let clip = clips(next, "video-1")[0] as MediaClip;
    expect([clip.start, clip.duration, clip.source_in]).toEqual([3, 7, 3]);
    next = trimClip(next, clipId, "start", -5, VIDEO);
    clip = clips(next, "video-1")[0] as MediaClip;
    expect([clip.start, clip.source_in]).toEqual([0, 0]);
  });

  it("trims the end within the file length", () => {
    const { doc, clipId } = addMediaClip(emptyDoc(), VIDEO)!;
    expect(clips(trimClip(doc, clipId, "end", 99, VIDEO), "video-1")[0].duration).toBe(10);
    expect(clips(trimClip(doc, clipId, "end", 4, VIDEO), "video-1")[0].duration).toBe(4);
  });

  it("splits a clip keeping footage continuous", () => {
    const { doc, clipId } = addMediaClip(emptyDoc(), VIDEO)!;
    const result = splitClip(doc, clipId, 4)!;
    const [left, right] = clips(result.doc, "video-1") as MediaClip[];
    expect([left.start, left.duration, left.source_in]).toEqual([0, 4, 0]);
    expect([right.start, right.duration, right.source_in]).toEqual([4, 6, 4]);
    expect(splitClip(doc, clipId, 0.05)).toBeNull();
  });

  it("changing speed changes the duration", () => {
    const { doc, clipId } = addMediaClip(emptyDoc(), VIDEO)!;
    const fast = updateClip(doc, clipId, { speed: 2 }, VIDEO);
    expect(clips(fast, "video-1")[0].duration).toBe(5);
    const slow = updateClip(fast, clipId, { speed: 0.5 }, VIDEO);
    expect(clips(slow, "video-1")[0].duration).toBe(20);
  });

  it("removing a clip drops its transition", () => {
    let doc = addMediaClip(emptyDoc(), IMAGE)!.doc;
    const first = clips(doc, "video-1")[0].id;
    doc = addMediaClip(doc, IMAGE)!.doc;
    doc = setTransition(doc, first, { kind: "fade", duration: 1 });
    expect(doc.tracks[0].transitions).toHaveLength(1);
    expect(removeClip(doc, first).tracks[0].transitions).toHaveLength(0);
  });

  it("locked tracks don't change", () => {
    const { doc, clipId } = addMediaClip(emptyDoc(), IMAGE)!;
    const locked = { ...doc, tracks: doc.tracks.map((t) => (t.id === "video-1" ? { ...t, locked: true } : t)) };
    expect(moveClip(locked, clipId, 3)).toBe(locked);
  });
});

describe("playback helpers", () => {
  it("finds active clips and fades around a cut", () => {
    let doc = addMediaClip(emptyDoc(), IMAGE)!.doc;
    const first = clips(doc, "video-1")[0];
    doc = addMediaClip(doc, IMAGE)!.doc;
    doc = setTransition(doc, first.id, { kind: "fade", duration: 1 });
    const track = doc.tracks[0];
    const [a, b] = track.clips;
    expect(activeClips(doc, 4.9).map((x) => x.clip.id)).toEqual([a.id]);
    expect(transitionOpacity(track, a, 4.75)).toBeCloseTo(0.5);
    expect(transitionOpacity(track, b, 5.25)).toBeCloseTo(0.5);
    expect(transitionOpacity(track, b, 7)).toBe(1);
  });

  it("snaps to nearby points", () => {
    expect(snap(4.93, [0, 5, 10], 0.1)).toBe(5);
    expect(snap(4.5, [0, 5, 10], 0.1)).toBe(4.5);
  });
});

describe("history", () => {
  it("undoes, redoes and coalesces slider drags", () => {
    const d0 = emptyDoc();
    const d1 = addMediaClip(d0, IMAGE)!.doc;
    const d2 = { ...d1 };
    const d3 = { ...d1 };
    let s = historyReducer({ past: [], present: d0, future: [], lastKey: null, version: 0 }, { type: "commit", doc: d1 });
    s = historyReducer(s, { type: "commit", doc: d2, key: "opacity" });
    s = historyReducer(s, { type: "commit", doc: d3, key: "opacity" });
    expect(s.past).toHaveLength(2);
    s = historyReducer(s, { type: "undo" });
    expect(s.present).toBe(d1);
    s = historyReducer(s, { type: "redo" });
    expect(s.present).toBe(d3);
  });
});
