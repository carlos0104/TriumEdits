import { useRef, useState, type DragEvent, type PointerEvent as ReactPointerEvent } from "react";
import { Eye, EyeOff, Lock, Unlock, Volume2, VolumeX } from "lucide-react";
import {
  clipEnd,
  docDuration,
  findClip,
  moveClip,
  snap,
  snapPoints,
  trimClip,
  type Clip,
  type Doc,
  type Track,
} from "./document";
import type { EditorAsset } from "./types";
import { formatDuration } from "../format";

export const ASSET_MIME = "application/x-trium-asset";
const HEADER = 128;
const SNAP_PX = 8;

type Props = {
  doc: Doc;
  assets: Map<string, EditorAsset>;
  time: number;
  pxPerSec: number;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onSeek: (time: number) => void;
  onChange: (doc: Doc, key?: string) => void;
  onDropAsset: (assetId: string, trackId: string, time: number) => void;
  onTrackChange: (trackId: string, patch: Partial<Pick<Track, "muted" | "locked" | "hidden">>) => void;
};

type Drag = {
  mode: "move" | "start" | "end";
  clipId: string;
  base: Doc;
  pointerX: number;
  start: number;
  end: number;
  key: string;
};

const TRACK_LABELS: Record<string, string> = { video: "Vídeo", overlay: "Sobreposição", audio: "Áudio", text: "Texto", captions: "Legendas" };

function tickStep(pxPerSec: number): number {
  for (const step of [0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300]) if (step * pxPerSec >= 70) return step;
  return 600;
}

export function Timeline(props: Props) {
  const { doc, assets, time, pxPerSec, selectedId } = props;
  const scroller = useRef<HTMLDivElement>(null);
  const drag = useRef<Drag | null>(null);
  const [dropTrack, setDropTrack] = useState<string | null>(null);

  const total = Math.max(docDuration(doc) + 10, 30);
  const width = total * pxPerSec;
  const step = tickStep(pxPerSec);
  const ticks: number[] = [];
  for (let t = 0; t <= total; t += step) ticks.push(t);

  const timeAt = (clientX: number) => {
    const el = scroller.current!;
    const rect = el.getBoundingClientRect();
    return Math.max(0, (clientX - rect.left - HEADER + el.scrollLeft) / pxPerSec);
  };

  const trackAt = (clientY: number): string | null => {
    const rows = scroller.current?.querySelectorAll<HTMLElement>("[data-track-id]") ?? [];
    for (const row of rows) {
      const r = row.getBoundingClientRect();
      if (clientY >= r.top && clientY <= r.bottom) return row.dataset.trackId ?? null;
    }
    return null;
  };

  function seekFromPointer(event: ReactPointerEvent) {
    props.onSeek(timeAt(event.clientX));
    const move = (e: PointerEvent) => props.onSeek(timeAt(e.clientX));
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", up);
  }

  function beginDrag(event: ReactPointerEvent, clip: Clip, mode: Drag["mode"]) {
    event.stopPropagation();
    // On touch screens the first tap only selects, so a swipe over the clips still scrolls the timeline.
    // Once selected, the clip stops panning (CSS touch-action) and can be dragged or trimmed.
    if (event.pointerType === "touch" && props.selectedId !== clip.id) {
      props.onSelect(clip.id);
      return;
    }
    event.preventDefault();
    props.onSelect(clip.id);
    drag.current = {
      mode,
      clipId: clip.id,
      base: doc,
      pointerX: event.clientX,
      start: clip.start,
      end: clipEnd(clip),
      key: `drag-${clip.id}-${Date.now()}`,
    };
    const tolerance = SNAP_PX / pxPerSec;
    const points = snapPoints(doc, clip.id, time);
    const move = (e: PointerEvent) => {
      const d = drag.current;
      if (!d) return;
      const delta = (e.clientX - d.pointerX) / pxPerSec;
      const found = findClip(d.base, d.clipId);
      if (!found) return;
      const asset = found.clip.type === "text" ? undefined : assets.get(found.clip.asset_id);
      let next: Doc;
      if (d.mode === "move") {
        let start = d.start + delta;
        const snappedStart = snap(start, points, tolerance);
        const snappedEnd = snap(start + found.clip.duration, points, tolerance) - found.clip.duration;
        start = Math.abs(snappedStart - start) <= Math.abs(snappedEnd - start) ? snappedStart : snappedEnd;
        next = moveClip(d.base, d.clipId, start, trackAt(e.clientY) ?? undefined);
      } else if (d.mode === "start") {
        next = trimClip(d.base, d.clipId, "start", snap(d.start + delta, points, tolerance), asset);
      } else {
        next = trimClip(d.base, d.clipId, "end", snap(d.end + delta, points, tolerance), asset);
      }
      props.onChange(next, d.key);
    };
    const up = () => {
      drag.current = null;
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", up);
  }

  function onDrop(event: DragEvent, track: Track) {
    event.preventDefault();
    setDropTrack(null);
    const assetId = event.dataTransfer.getData(ASSET_MIME);
    if (assetId) props.onDropAsset(assetId, track.id, timeAt(event.clientX));
  }

  return (
    <div className="timeline" ref={scroller} onPointerDown={() => props.onSelect(null)}>
      <div className="timeline__inner" style={{ width: width + HEADER }}>
        <div className="timeline__row timeline__row--ruler">
          <div className="timeline__header" />
          <div className="ruler" style={{ width }} onPointerDown={(e) => { e.stopPropagation(); seekFromPointer(e); }}>
            {ticks.map((t) => (
              <span key={t} className="ruler__tick" style={{ left: t * pxPerSec }}>{formatDuration(t)}</span>
            ))}
          </div>
        </div>
        {doc.tracks.map((track) => (
          <div
            key={track.id}
            className={`timeline__row${dropTrack === track.id ? " timeline__row--drop" : ""}${track.locked ? " timeline__row--locked" : ""}`}
            data-track-id={track.id}
            onDragOver={(e) => {
              if (!e.dataTransfer.types.includes(ASSET_MIME)) return;
              e.preventDefault();
              setDropTrack(track.id);
            }}
            onDragLeave={() => setDropTrack(null)}
            onDrop={(e) => onDrop(e, track)}
          >
            <div className="timeline__header">
              <span className="truncate">{track.name || TRACK_LABELS[track.kind]}</span>
              <div className="timeline__toggles">
                {track.kind !== "audio" && (
                  <button type="button" aria-label={track.hidden ? `Mostrar ${track.name}` : `Ocultar ${track.name}`} aria-pressed={track.hidden} onClick={() => props.onTrackChange(track.id, { hidden: !track.hidden })}>
                    {track.hidden ? <EyeOff size={14} /> : <Eye size={14} />}
                  </button>
                )}
                {(track.kind === "audio" || track.kind === "video" || track.kind === "overlay") && (
                  <button type="button" aria-label={track.muted ? `Ativar som de ${track.name}` : `Silenciar ${track.name}`} aria-pressed={track.muted} onClick={() => props.onTrackChange(track.id, { muted: !track.muted })}>
                    {track.muted ? <VolumeX size={14} /> : <Volume2 size={14} />}
                  </button>
                )}
                <button type="button" aria-label={track.locked ? `Desbloquear ${track.name}` : `Bloquear ${track.name}`} aria-pressed={track.locked} onClick={() => props.onTrackChange(track.id, { locked: !track.locked })}>
                  {track.locked ? <Lock size={14} /> : <Unlock size={14} />}
                </button>
              </div>
            </div>
            <div className="lane" style={{ width }}>
              {track.clips.map((clip) => {
                const asset = clip.type === "text" ? undefined : assets.get(clip.asset_id);
                const label = clip.type === "text" ? clip.text : asset?.title ?? "Arquivo removido";
                const hasTransition = track.transitions.some((tr) => tr.after_clip_id === clip.id);
                return (
                  <div
                    key={clip.id}
                    className={`clip clip--${clip.type}${clip.id === selectedId ? " clip--selected" : ""}`}
                    style={{
                      left: clip.start * pxPerSec,
                      width: Math.max(4, clip.duration * pxPerSec),
                      backgroundImage: asset?.thumbnail_url && clip.type !== "audio" ? `url(${asset.thumbnail_url})` : undefined,
                    }}
                    title={`${label} · ${formatDuration(clip.duration)}`}
                    onPointerDown={(e) => !track.locked && beginDrag(e, clip, "move")}
                    data-clip-id={clip.id}
                  >
                    <span className="clip__handle clip__handle--start" onPointerDown={(e) => !track.locked && beginDrag(e, clip, "start")} />
                    <span className="clip__label">{label}</span>
                    {hasTransition && <span className="clip__transition" aria-label="Transição">⋈</span>}
                    <span className="clip__handle clip__handle--end" onPointerDown={(e) => !track.locked && beginDrag(e, clip, "end")} />
                  </div>
                );
              })}
            </div>
          </div>
        ))}
        <div className="playhead" style={{ left: HEADER + time * pxPerSec }} aria-hidden="true" />
      </div>
    </div>
  );
}
