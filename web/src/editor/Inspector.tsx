import type { ReactNode } from "react";
import { findClip, setTransition, updateClip, type Doc, type MediaClip, type TextAnimation, type TextClip, type Transform } from "./document";
import type { EditorAsset } from "./types";
import { AutoTools } from "./AutoTools";
import { formatDuration } from "../format";

type Props = {
  doc: Doc;
  selectedId: string | null;
  assets: Map<string, EditorAsset>;
  onChange: (doc: Doc, key?: string) => void;
};

function Slider(props: { label: string; value: number; min: number; max: number; step: number; format?: (v: number) => string; onChange: (v: number) => void }) {
  return (
    <label className="slider">
      <span>{props.label}</span>
      <input type="range" min={props.min} max={props.max} step={props.step} value={props.value} onChange={(e) => props.onChange(Number(e.target.value))} />
      <output>{props.format ? props.format(props.value) : props.value}</output>
    </label>
  );
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <fieldset className="inspector__group">
      <legend>{title}</legend>
      {children}
    </fieldset>
  );
}

const pct = (v: number) => `${Math.round(v * 100)}%`;

export function Inspector({ doc, selectedId, assets, onChange }: Props) {
  const found = selectedId ? findClip(doc, selectedId) : null;
  if (!found) {
    return (
      <div className="inspector inspector--empty">
        <p className="muted small">Selecione um item na linha do tempo ou na prévia para ajustar.</p>
        <Group title="Projeto">
          <label className="field">
            <span>Cor de fundo</span>
            <input type="color" value={doc.canvas.background} onChange={(e) => onChange({ ...doc, canvas: { ...doc.canvas, background: e.target.value } }, "background")} />
          </label>
          <p className="muted small">{doc.canvas.width}×{doc.canvas.height} · {doc.canvas.fps} fps</p>
        </Group>
      </div>
    );
  }
  const { clip, track } = found;
  const asset = clip.type === "text" ? undefined : assets.get(clip.asset_id);
  const set = (patch: Partial<MediaClip> | Partial<TextClip>, key: string) => onChange(updateClip(doc, clip.id, patch, asset), `${key}-${clip.id}`);
  const setTransform = (patch: Partial<Transform>, key: string) => set({ transform: { ...clip.transform!, ...patch } } as Partial<MediaClip>, key);
  const transition = track.transitions.find((tr) => tr.after_clip_id === clip.id);

  return (
    <div className="inspector">
      <p className="muted small">
        {clip.type === "text" ? "Texto" : asset?.title ?? "Arquivo"} · início {formatDuration(clip.start)} · duração {clip.duration.toFixed(1)} s
      </p>

      {clip.type === "text" && (
        <Group title="Texto">
          <textarea aria-label="Texto" rows={3} maxLength={5000} value={clip.text} onChange={(e) => set({ text: e.target.value }, "text")} />
          <Slider label="Tamanho" value={clip.style.font_size} min={16} max={240} step={2} onChange={(v) => set({ style: { ...clip.style, font_size: v } }, "font-size")} />
          <div className="row">
            <label className="field field--inline">
              <span>Cor</span>
              <input type="color" value={clip.style.color.slice(0, 7)} onChange={(e) => set({ style: { ...clip.style, color: e.target.value.toUpperCase() } }, "color")} />
            </label>
            <label className="field field--inline">
              <span>Fundo</span>
              <input type="checkbox" checked={clip.style.background != null} onChange={(e) => set({ style: { ...clip.style, background: e.target.checked ? "#000000B3" : null } }, "bg")} />
            </label>
            {clip.style.background && (
              <input type="color" aria-label="Cor do fundo" value={clip.style.background.slice(0, 7)} onChange={(e) => set({ style: { ...clip.style, background: `${e.target.value.toUpperCase()}B3` } }, "bg-color")} />
            )}
            <label className="field field--inline">
              <span>Negrito</span>
              <input type="checkbox" checked={clip.style.bold} onChange={(e) => set({ style: { ...clip.style, bold: e.target.checked } }, "bold")} />
            </label>
          </div>
          <label className="field">
            <span>Animação</span>
            <select value={clip.style.animation ?? "none"} onChange={(e) => set({ style: { ...clip.style, animation: e.target.value as TextAnimation } }, "animation")}>
              <option value="none">Nenhuma</option>
              <option value="karaoke">Destacar a palavra falada</option>
              <option value="word">Uma palavra por vez</option>
              <option value="pop">Surgir com impacto</option>
            </select>
          </label>
          <div className="row">
            {(clip.style.animation === "karaoke" || clip.style.animation === "word") && (
              <label className="field field--inline">
                <span>Destaque</span>
                <input type="color" value={(clip.style.highlight ?? "#FACC15").slice(0, 7)} onChange={(e) => set({ style: { ...clip.style, highlight: e.target.value.toUpperCase() } }, "highlight")} />
              </label>
            )}
            <label className="field field--inline">
              <span>Contorno</span>
              <input type="checkbox" checked={!!clip.style.outline} onChange={(e) => set({ style: { ...clip.style, outline: e.target.checked } }, "outline")} />
            </label>
          </div>
          <div className="chips" role="group" aria-label="Alinhamento">
            {(["left", "center", "right"] as const).map((a) => (
              <button key={a} type="button" className={clip.style.align === a ? "chip chip--active" : "chip"} aria-pressed={clip.style.align === a} onClick={() => set({ style: { ...clip.style, align: a } }, "align")}>
                {{ left: "Esquerda", center: "Centro", right: "Direita" }[a]}
              </button>
            ))}
          </div>
        </Group>
      )}

      {clip.type !== "audio" && (
        <Group title="Posição">
          <Slider label="Horizontal" value={clip.transform.x} min={0} max={1} step={0.01} format={pct} onChange={(v) => setTransform({ x: v }, "x")} />
          <Slider label="Vertical" value={clip.transform.y} min={0} max={1} step={0.01} format={pct} onChange={(v) => setTransform({ y: v }, "y")} />
          <Slider label="Escala" value={clip.transform.scale} min={0.1} max={5} step={0.05} format={pct} onChange={(v) => setTransform({ scale: v }, "scale")} />
          <Slider label="Rotação" value={clip.transform.rotation} min={-180} max={180} step={1} format={(v) => `${v}°`} onChange={(v) => setTransform({ rotation: v }, "rotation")} />
          <Slider label="Opacidade" value={clip.transform.opacity} min={0} max={1} step={0.01} format={pct} onChange={(v) => setTransform({ opacity: v }, "opacity")} />
        </Group>
      )}

      {(clip.type === "video" || clip.type === "image") && (
        <Group title="Cor">
          <Slider label="Brilho" value={clip.adjustments.brightness} min={-1} max={1} step={0.01} format={(v) => v.toFixed(2)} onChange={(v) => set({ adjustments: { ...clip.adjustments, brightness: v } }, "brightness")} />
          <Slider label="Contraste" value={clip.adjustments.contrast} min={0} max={3} step={0.01} format={pct} onChange={(v) => set({ adjustments: { ...clip.adjustments, contrast: v } }, "contrast")} />
          <Slider label="Saturação" value={clip.adjustments.saturation} min={0} max={3} step={0.01} format={pct} onChange={(v) => set({ adjustments: { ...clip.adjustments, saturation: v } }, "saturation")} />
        </Group>
      )}

      {(clip.type === "video" || clip.type === "audio") && (
        <Group title="Reprodução">
          <Slider label="Velocidade" value={clip.speed} min={0.25} max={4} step={0.25} format={(v) => `${v}×`} onChange={(v) => set({ speed: v }, "speed")} />
          <Slider label="Volume" value={clip.volume} min={0} max={2} step={0.05} format={pct} onChange={(v) => set({ volume: v }, "volume")} />
        </Group>
      )}

      {(clip.type === "video" || clip.type === "audio") && <AutoTools doc={doc} clip={clip} onChange={(d) => onChange(d)} />}

      {(track.kind === "video" || track.kind === "overlay") && (
        <Group title="Transição no fim">
          <div className="chips" role="group" aria-label="Transição">
            <button type="button" className={!transition ? "chip chip--active" : "chip"} aria-pressed={!transition} onClick={() => onChange(setTransition(doc, clip.id, null))}>Corte seco</button>
            <button type="button" className={transition?.kind === "fade" ? "chip chip--active" : "chip"} aria-pressed={transition?.kind === "fade"} onClick={() => onChange(setTransition(doc, clip.id, { kind: "fade", duration: transition?.duration ?? 0.8 }))}>Fade</button>
          </div>
          {transition && (
            <Slider label="Duração" value={transition.duration} min={0.2} max={3} step={0.1} format={(v) => `${v.toFixed(1)} s`} onChange={(v) => onChange(setTransition(doc, clip.id, { kind: transition.kind, duration: v }), `transition-${clip.id}`)} />
          )}
        </Group>
      )}
    </div>
  );
}
