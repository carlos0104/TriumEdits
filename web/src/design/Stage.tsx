import { useEffect, useLayoutEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { findLayer, snapBox, updateLayer, type DesignDoc, type Layer } from "./document";
import { drawDesign, type ImageMap } from "./render";

type Props = {
  doc: DesignDoc;
  images: ImageMap;
  fontsReady: boolean;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onChange: (doc: DesignDoc, key?: string) => void;
  onEditText: (id: string) => void;
};

type Handle = "nw" | "ne" | "sw" | "se";
const HANDLES: Handle[] = ["nw", "ne", "sw", "se"];
const SIGNS: Record<Handle, [number, number]> = { nw: [-1, -1], ne: [1, -1], sw: [-1, 1], se: [1, 1] };

type Gesture =
  | { kind: "move"; id: string; px: number; py: number; x: number; y: number; key: string }
  | { kind: "resize"; id: string; handle: Handle; px: number; py: number; layer: Layer; key: string }
  | { kind: "rotate"; id: string; cx: number; cy: number; key: string };

let gestureCounter = 0;

/** Canvas preview plus a transparent overlay for picking, moving, resizing and rotating layers. */
export function Stage({ doc, images, fontsReady, selectedId, onSelect, onChange, onEditText }: Props) {
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [box, setBox] = useState({ width: 0, height: 0 });
  const [guides, setGuides] = useState<{ v: number[]; h: number[] }>({ v: [], h: [] });
  const gesture = useRef<Gesture | null>(null);
  const latest = useRef(doc);
  latest.current = doc;

  useLayoutEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => setBox({ width: entry.contentRect.width, height: entry.contentRect.height }));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const margin = 32;
  const scale = box.width
    ? Math.min((box.width - margin * 2) / doc.canvas.width, (box.height - margin * 2) / doc.canvas.height)
    : 0;
  const viewW = Math.max(1, Math.round(doc.canvas.width * scale));
  const viewH = Math.max(1, Math.round(doc.canvas.height * scale));

  useEffect(() => {
    const el = canvas.current;
    if (!el || scale <= 0) return;
    const dpr = window.devicePixelRatio || 1;
    el.width = Math.round(viewW * dpr);
    el.height = Math.round(viewH * dpr);
    const ctx = el.getContext("2d");
    if (ctx) drawDesign(ctx, doc, images, scale * dpr);
  }, [doc, images, scale, viewW, viewH, fontsReady]);

  function toCanvas(e: { clientX: number; clientY: number }) {
    const rect = canvas.current!.getBoundingClientRect();
    return { x: (e.clientX - rect.left) / scale, y: (e.clientY - rect.top) / scale };
  }

  function begin(e: ReactPointerEvent, g: Gesture) {
    e.stopPropagation();
    e.preventDefault();
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    gesture.current = g;
  }

  function onLayerDown(e: ReactPointerEvent, layer: Layer) {
    onSelect(layer.id);
    if (layer.locked || e.button !== 0) return;
    const p = toCanvas(e);
    begin(e, { kind: "move", id: layer.id, px: p.x, py: p.y, x: layer.x, y: layer.y, key: `move-${++gestureCounter}` });
  }

  function onHandleDown(e: ReactPointerEvent, layer: Layer, handle: Handle) {
    const p = toCanvas(e);
    begin(e, { kind: "resize", id: layer.id, handle, px: p.x, py: p.y, layer, key: `resize-${++gestureCounter}` });
  }

  function onRotateDown(e: ReactPointerEvent, layer: Layer) {
    begin(e, { kind: "rotate", id: layer.id, cx: layer.x + layer.width / 2, cy: layer.y + layer.height / 2, key: `rotate-${++gestureCounter}` });
  }

  function onPointerMove(e: ReactPointerEvent) {
    const g = gesture.current;
    if (!g) return;
    const p = toCanvas(e);
    const current = latest.current;
    const layer = findLayer(current, g.id);
    if (!layer) return;
    if (g.kind === "move") {
      const moved = { x: g.x + p.x - g.px, y: g.y + p.y - g.py, width: layer.width, height: layer.height };
      const snapped = e.altKey ? { ...moved, guides: { v: [], h: [] } } : snapBox(moved, current.canvas, 6 / scale);
      setGuides(snapped.guides);
      onChange(updateLayer(current, g.id, { x: Math.round(snapped.x), y: Math.round(snapped.y) }), g.key);
    } else if (g.kind === "resize") {
      const start = g.layer;
      const [sx, sy] = SIGNS[g.handle];
      const theta = (start.rotation * Math.PI) / 180;
      const dx = p.x - g.px;
      const dy = p.y - g.py;
      // Pointer movement in the layer's own (rotated) frame.
      const lx = dx * Math.cos(theta) + dy * Math.sin(theta);
      const ly = -dx * Math.sin(theta) + dy * Math.cos(theta);
      const min = 8 / scale;
      let w = Math.max(min, start.width + sx * lx);
      let h = Math.max(min, start.height + sy * ly);
      if (start.type === "image" || e.shiftKey) {
        const k = Math.max(w / start.width, h / start.height);
        w = start.width * k;
        h = start.height * k;
      }
      // Keep the opposite corner where it was.
      const cdx = (sx * (w - start.width)) / 2;
      const cdy = (sy * (h - start.height)) / 2;
      const cx = start.x + start.width / 2 + cdx * Math.cos(theta) - cdy * Math.sin(theta);
      const cy = start.y + start.height / 2 + cdx * Math.sin(theta) + cdy * Math.cos(theta);
      onChange(updateLayer(current, g.id, { x: Math.round(cx - w / 2), y: Math.round(cy - h / 2), width: Math.round(w), height: Math.round(h) }), g.key);
    } else {
      let angle = (Math.atan2(p.y - g.cy, p.x - g.cx) * 180) / Math.PI + 90;
      if (angle > 180) angle -= 360;
      const nearest = Math.round(angle / 15) * 15;
      if (!e.shiftKey && Math.abs(angle - nearest) < 4) angle = nearest;
      onChange(updateLayer(current, g.id, { rotation: Math.round(angle * 10) / 10 }), g.key);
    }
  }

  function onPointerUp() {
    gesture.current = null;
    setGuides({ v: [], h: [] });
  }

  const selected = findLayer(doc, selectedId);

  return (
    <div className="design-stage" ref={wrap} onPointerDown={() => onSelect(null)}>
      {scale > 0 && (
        <div className="design-stage__page" style={{ width: viewW, height: viewH }} onPointerMove={onPointerMove} onPointerUp={onPointerUp} onPointerCancel={onPointerUp}>
          <canvas ref={canvas} style={{ width: viewW, height: viewH }} aria-label="Prévia da arte" role="img" />
          {doc.layers.map((layer) =>
            layer.hidden ? null : (
              <div
                key={layer.id}
                className="design-hit"
                data-layer={layer.id}
                style={{
                  left: layer.x * scale,
                  top: layer.y * scale,
                  width: layer.width * scale,
                  height: layer.height * scale,
                  transform: `rotate(${layer.rotation}deg)`,
                  cursor: layer.locked ? "default" : "move",
                }}
                onPointerDown={(e) => onLayerDown(e, layer)}
                onDoubleClick={() => layer.type === "text" && onEditText(layer.id)}
              />
            ),
          )}
          {selected && !selected.hidden && (
            <div
              className={`design-selection${selected.locked ? " design-selection--locked" : ""}`}
              style={{
                left: selected.x * scale,
                top: selected.y * scale,
                width: selected.width * scale,
                height: selected.height * scale,
                transform: `rotate(${selected.rotation}deg)`,
              }}
            >
              {!selected.locked && (
                <>
                  {HANDLES.map((h) => (
                    <span
                      key={h}
                      className={`design-handle design-handle--${h}`}
                      onPointerDown={(e) => onHandleDown(e, selected, h)}
                      aria-hidden="true"
                    />
                  ))}
                  <span className="design-rotate" onPointerDown={(e) => onRotateDown(e, selected)} aria-hidden="true" title="Girar" />
                </>
              )}
            </div>
          )}
          {guides.v.map((v) => <span key={`v${v}`} className="design-guide design-guide--v" style={{ left: v * scale }} />)}
          {guides.h.map((h) => <span key={`h${h}`} className="design-guide design-guide--h" style={{ top: h * scale }} />)}
        </div>
      )}
    </div>
  );
}
