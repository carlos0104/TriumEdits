import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from "react";
import { activeClips, clipEnd, transitionOpacity, type Clip, type Doc, type MediaClip, type TextClip } from "./document";
import type { EditorAsset } from "./types";

type Props = {
  doc: Doc;
  assets: Map<string, EditorAsset>;
  time: number;
  playing: boolean;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
};

/** Size of media fitted inside the canvas (scale 1 = "contain"); the renderer uses the same rule. */
export function fitSize(mediaW: number, mediaH: number, canvasW: number, canvasH: number): [number, number] {
  const ratio = Math.min(canvasW / mediaW, canvasH / mediaH);
  return [mediaW * ratio, mediaH * ratio];
}

function cssFilter(clip: MediaClip): string {
  const a = clip.adjustments;
  return `brightness(${Math.max(0, 1 + a.brightness)}) contrast(${a.contrast}) saturate(${a.saturation})`;
}

function placement(clip: Clip, width: number, height: number, canvas: Doc["canvas"], opacity: number): CSSProperties {
  const t = clip.transform;
  return {
    position: "absolute",
    left: t.x * canvas.width,
    top: t.y * canvas.height,
    width,
    height,
    opacity: t.opacity * opacity,
    transform: `translate(-50%, -50%) rotate(${t.rotation}deg) scale(${t.scale})`,
  };
}

/** Keeps each <video>/<audio> element in step with the timeline clock. */
function syncMedia(el: HTMLMediaElement, clip: MediaClip, time: number, playing: boolean, active: boolean, muted: boolean) {
  if (!active) {
    if (!el.paused) el.pause();
    return;
  }
  const target = clip.source_in + (time - clip.start) * clip.speed;
  el.muted = muted;
  el.volume = Math.min(1, Math.max(0, clip.volume)); // the browser caps at 100%; the export applies boosts
  if (el.playbackRate !== clip.speed) el.playbackRate = clip.speed;
  const drift = Math.abs(el.currentTime - target);
  if (playing) {
    if (drift > 0.25) el.currentTime = target;
    if (el.paused) void el.play().catch(() => undefined);
  } else {
    if (!el.paused) el.pause();
    if (drift > 0.03) el.currentTime = target;
  }
}

export function Preview({ doc, assets, time, playing, selectedId, onSelect }: Props) {
  const frame = useRef<HTMLDivElement>(null);
  const media = useRef(new Map<string, HTMLMediaElement>());
  const [scale, setScale] = useState(0.2);
  const { canvas } = doc;

  useLayoutEffect(() => {
    const el = frame.current;
    if (!el) return;
    const update = () => setScale(Math.min(el.clientWidth / canvas.width, el.clientHeight / canvas.height));
    update();
    const observer = new ResizeObserver(update);
    observer.observe(el);
    return () => observer.disconnect();
  }, [canvas.width, canvas.height]);

  const active = activeClips(doc, time);
  const activeIds = new Set(active.map((a) => a.clip.id));

  useEffect(() => {
    for (const track of doc.tracks) {
      for (const clip of track.clips) {
        if (clip.type !== "video" && clip.type !== "audio") continue;
        const el = media.current.get(clip.id);
        if (el) syncMedia(el, clip, time, playing, activeIds.has(clip.id), track.muted);
      }
    }
  });

  const layers: React.ReactNode[] = [];
  const sounds: React.ReactNode[] = [];
  for (const track of doc.tracks) {
    for (const clip of track.clips) {
      const isActive = activeIds.has(clip.id) && !track.hidden;
      const fade = isActive ? transitionOpacity(track, clip, time) : 0;
      const register = (el: HTMLMediaElement | null) => {
        if (el) media.current.set(clip.id, el);
        else media.current.delete(clip.id);
      };
      const select = (event: React.PointerEvent) => {
        event.stopPropagation();
        onSelect(clip.id);
      };
      const selectedClass = clip.id === selectedId ? " stage__item--selected" : "";
      if (clip.type === "audio") {
        const asset = assets.get(clip.asset_id);
        if (asset) sounds.push(<audio key={clip.id} ref={register} src={asset.content_url} preload="auto" />);
        continue;
      }
      if (clip.type === "text") {
        const c = clip as TextClip;
        const s = c.style;
        layers.push(
          <div
            key={clip.id}
            className={`stage__item stage__text${selectedClass}`}
            onPointerDown={select}
            style={{
              ...placement(c, canvas.width * 0.9, NaN, canvas, fade),
              height: "auto",
              display: isActive ? "block" : "none",
              fontFamily: `${s.font_family}, Inter, sans-serif`,
              fontSize: s.font_size,
              fontWeight: s.bold ? 700 : 400,
              color: s.color,
              textAlign: s.align,
            }}
          >
            <span style={{ background: s.background ?? "transparent", padding: s.background ? "0.1em 0.3em" : 0, boxDecorationBreak: "clone", WebkitBoxDecorationBreak: "clone" }}>
              {c.text}
            </span>
          </div>,
        );
        continue;
      }
      const asset = assets.get(clip.asset_id);
      if (!asset) continue;
      const [w, h] = fitSize(asset.width ?? canvas.width, asset.height ?? canvas.height, canvas.width, canvas.height);
      const style: CSSProperties = { ...placement(clip, w, h, canvas, fade), filter: cssFilter(clip), display: isActive ? "block" : "none" };
      layers.push(
        clip.type === "video" ? (
          <video key={clip.id} ref={register} src={asset.content_url} preload="auto" playsInline className={`stage__item${selectedClass}`} style={style} onPointerDown={select} />
        ) : (
          <img key={clip.id} src={asset.content_url} alt="" draggable={false} className={`stage__item${selectedClass}`} style={style} onPointerDown={select} />
        ),
      );
    }
  }

  const ended = time >= Math.max(...doc.tracks.flatMap((t) => t.clips.map(clipEnd)), 0);
  return (
    <div ref={frame} className="preview" onPointerDown={() => onSelect(null)}>
      <div
        className="stage"
        aria-label="Prévia do vídeo"
        style={{ width: canvas.width, height: canvas.height, background: canvas.background, transform: `translate(-50%, -50%) scale(${scale})` }}
      >
        {layers}
        {active.length === 0 && !ended && <div className="stage__empty">Adicione mídia à linha do tempo</div>}
      </div>
      <div hidden>{sounds}</div>
    </div>
  );
}
