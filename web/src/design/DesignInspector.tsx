import type { ReactNode, RefObject } from "react";
import {
  AlignCenter,
  AlignCenterHorizontal,
  AlignCenterVertical,
  AlignEndHorizontal,
  AlignEndVertical,
  AlignLeft,
  AlignRight,
  AlignStartHorizontal,
  AlignStartVertical,
  ArrowDown,
  ArrowDownToLine,
  ArrowUp,
  ArrowUpToLine,
  Bold,
  CaseUpper,
  Copy,
  Eye,
  EyeOff,
  FlipHorizontal,
  Italic,
  Lock,
  LockOpen,
  Trash2,
} from "lucide-react";
import { FONTS, HAS_BOLD, type FontFamily } from "./fonts";
import {
  alignLayer,
  findLayer,
  layerLabel,
  reorderLayer,
  updateLayer,
  type DesignDoc,
  type ImageLayer,
  type Layer,
  type ShapeLayer,
  type TextLayer,
} from "./document";

type Props = {
  doc: DesignDoc;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onChange: (doc: DesignDoc, key?: string) => void;
  onDuplicate: () => void;
  onDelete: () => void;
  textRef: RefObject<HTMLTextAreaElement | null>;
};

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <fieldset className="inspector__group">
      <legend>{title}</legend>
      {children}
    </fieldset>
  );
}

function Slider(props: { label: string; value: number; min: number; max: number; step: number; format?: (v: number) => string; onChange: (v: number) => void }) {
  return (
    <label className="slider">
      <span>{props.label}</span>
      <input type="range" min={props.min} max={props.max} step={props.step} value={props.value} onChange={(e) => props.onChange(Number(e.target.value))} />
      <output>{props.format ? props.format(props.value) : props.value}</output>
    </label>
  );
}

function NumberField({ label, value, onChange, min }: { label: string; value: number; min?: number; onChange: (v: number) => void }) {
  return (
    <label className="number-field">
      <span>{label}</span>
      <input
        type="number"
        value={Math.round(value)}
        min={min}
        onChange={(e) => {
          const v = Number(e.target.value);
          if (Number.isFinite(v) && (min == null || v >= min)) onChange(v);
        }}
      />
    </label>
  );
}

function Toggle({ label, pressed, onClick, children, disabled }: { label: string; pressed?: boolean; onClick: () => void; children: ReactNode; disabled?: boolean }) {
  return (
    <button type="button" className={`icon-button${pressed ? " icon-button--on" : ""}`} aria-label={label} title={label} aria-pressed={pressed} onClick={onClick} disabled={disabled}>
      {children}
    </button>
  );
}

const pct = (v: number) => `${Math.round(v * 100)}%`;

export function DesignInspector({ doc, selectedId, onSelect, onChange, onDuplicate, onDelete, textRef }: Props) {
  const layer = findLayer(doc, selectedId);

  if (!layer) {
    return (
      <div className="inspector">
        <Group title="Arte">
          <label className="field field--row">
            <span>Cor de fundo</span>
            <input type="color" value={doc.canvas.background.slice(0, 7)} onChange={(e) => onChange({ ...doc, canvas: { ...doc.canvas, background: e.target.value } }, "background")} />
          </label>
          <p className="muted small">{doc.canvas.width}×{doc.canvas.height} px</p>
        </Group>
        <Group title={`Camadas (${doc.layers.length})`}>
          {doc.layers.length === 0 ? (
            <p className="muted small">Adicione textos, formas ou fotos pelo painel da esquerda.</p>
          ) : (
            <ol className="layer-list">
              {[...doc.layers].reverse().map((l) => (
                <li key={l.id}>
                  <button type="button" className="layer-list__item" onClick={() => onSelect(l.id)}>
                    <span className="truncate">{layerLabel(l)}</span>
                    {l.hidden && <EyeOff size={14} aria-label="oculta" />}
                    {l.locked && <Lock size={14} aria-label="travada" />}
                  </button>
                </li>
              ))}
            </ol>
          )}
        </Group>
      </div>
    );
  }

  const key = (k: string) => `${k}-${layer.id}`;
  const set = (patch: Partial<Layer>, k: string) => onChange(updateLayer(doc, layer.id, patch), key(k));

  return (
    <div className="inspector">
      <div className="row row--between">
        <strong className="truncate">{layerLabel(layer)}</strong>
        <div className="row">
          <Toggle label={layer.hidden ? "Mostrar" : "Ocultar"} onClick={() => set({ hidden: !layer.hidden }, "hidden")}>
            {layer.hidden ? <EyeOff size={16} /> : <Eye size={16} />}
          </Toggle>
          <Toggle label={layer.locked ? "Destravar" : "Travar"} pressed={layer.locked} onClick={() => set({ locked: !layer.locked }, "locked")}>
            {layer.locked ? <Lock size={16} /> : <LockOpen size={16} />}
          </Toggle>
          <Toggle label="Duplicar (Ctrl+D)" onClick={onDuplicate}><Copy size={16} /></Toggle>
          <Toggle label="Excluir (Delete)" onClick={onDelete}><Trash2 size={16} /></Toggle>
        </div>
      </div>

      {layer.type === "text" && <TextControls layer={layer} set={set} textRef={textRef} />}
      {layer.type === "shape" && <ShapeControls layer={layer} set={set} />}
      {layer.type === "image" && <ImageControls layer={layer} set={set} />}

      <Group title="Posição e tamanho">
        <div className="number-grid">
          <NumberField label="X" value={layer.x} onChange={(v) => set({ x: v }, "x")} />
          <NumberField label="Y" value={layer.y} onChange={(v) => set({ y: v }, "y")} />
          <NumberField label="Largura" value={layer.width} min={1} onChange={(v) => set({ width: v }, "w")} />
          <NumberField label="Altura" value={layer.height} min={1} onChange={(v) => set({ height: v }, "h")} />
        </div>
        <Slider label="Rotação" min={-180} max={180} step={1} value={layer.rotation} format={(v) => `${Math.round(v)}°`} onChange={(v) => set({ rotation: v }, "rotation")} />
        <Slider label="Opacidade" min={0} max={1} step={0.01} value={layer.opacity} format={pct} onChange={(v) => set({ opacity: v }, "opacity")} />
        <div className="row row--wrap" role="group" aria-label="Alinhar na arte">
          <Toggle label="Alinhar à esquerda" onClick={() => onChange(alignLayer(doc, layer.id, "left"))}><AlignStartVertical size={16} /></Toggle>
          <Toggle label="Centralizar na horizontal" onClick={() => onChange(alignLayer(doc, layer.id, "hcenter"))}><AlignCenterVertical size={16} /></Toggle>
          <Toggle label="Alinhar à direita" onClick={() => onChange(alignLayer(doc, layer.id, "right"))}><AlignEndVertical size={16} /></Toggle>
          <Toggle label="Alinhar ao topo" onClick={() => onChange(alignLayer(doc, layer.id, "top"))}><AlignStartHorizontal size={16} /></Toggle>
          <Toggle label="Centralizar na vertical" onClick={() => onChange(alignLayer(doc, layer.id, "vcenter"))}><AlignCenterHorizontal size={16} /></Toggle>
          <Toggle label="Alinhar à base" onClick={() => onChange(alignLayer(doc, layer.id, "bottom"))}><AlignEndHorizontal size={16} /></Toggle>
        </div>
      </Group>

      <Group title="Ordem">
        <div className="row row--wrap">
          <Toggle label="Trazer para frente" onClick={() => onChange(reorderLayer(doc, layer.id, "top"))}><ArrowUpToLine size={16} /></Toggle>
          <Toggle label="Subir uma camada" onClick={() => onChange(reorderLayer(doc, layer.id, "up"))}><ArrowUp size={16} /></Toggle>
          <Toggle label="Descer uma camada" onClick={() => onChange(reorderLayer(doc, layer.id, "down"))}><ArrowDown size={16} /></Toggle>
          <Toggle label="Enviar para trás" onClick={() => onChange(reorderLayer(doc, layer.id, "bottom"))}><ArrowDownToLine size={16} /></Toggle>
        </div>
      </Group>
    </div>
  );
}

type SetFn = (patch: Partial<Layer>, key: string) => void;

function TextControls({ layer, set, textRef }: { layer: TextLayer; set: SetFn; textRef: RefObject<HTMLTextAreaElement | null> }) {
  const setText = (patch: Partial<TextLayer>, k: string) => set(patch as Partial<Layer>, k);
  return (
    <Group title="Texto">
      <textarea ref={textRef} aria-label="Texto" rows={3} value={layer.text} maxLength={5000} onChange={(e) => setText({ text: e.target.value }, "text")} />
      <label className="field">
        <span>Fonte</span>
        <select value={layer.font_family} onChange={(e) => setText({ font_family: e.target.value as FontFamily }, "font")} style={{ fontFamily: layer.font_family }}>
          {FONTS.map((f) => <option key={f} value={f} style={{ fontFamily: f }}>{f}</option>)}
        </select>
      </label>
      <Slider label="Tamanho" min={8} max={400} step={1} value={layer.font_size} format={(v) => `${Math.round(v)}`} onChange={(v) => setText({ font_size: v }, "size")} />
      <div className="row row--wrap">
        <Toggle label="Negrito" pressed={layer.bold} onClick={() => setText({ bold: !layer.bold }, "bold")} disabled={!HAS_BOLD.has(layer.font_family)}><Bold size={16} /></Toggle>
        <Toggle label="Itálico" pressed={layer.italic} onClick={() => setText({ italic: !layer.italic }, "italic")}><Italic size={16} /></Toggle>
        <Toggle label="Maiúsculas" pressed={layer.uppercase} onClick={() => setText({ uppercase: !layer.uppercase }, "upper")}><CaseUpper size={16} /></Toggle>
        <Toggle label="Alinhar texto à esquerda" pressed={layer.align === "left"} onClick={() => setText({ align: "left" }, "align")}><AlignLeft size={16} /></Toggle>
        <Toggle label="Centralizar texto" pressed={layer.align === "center"} onClick={() => setText({ align: "center" }, "align")}><AlignCenter size={16} /></Toggle>
        <Toggle label="Alinhar texto à direita" pressed={layer.align === "right"} onClick={() => setText({ align: "right" }, "align")}><AlignRight size={16} /></Toggle>
      </div>
      <label className="field field--row">
        <span>Cor</span>
        <input type="color" value={layer.color.slice(0, 7)} onChange={(e) => setText({ color: e.target.value }, "color")} />
      </label>
      <label className="field field--row">
        <span>Fundo</span>
        <input type="checkbox" checked={layer.background != null} onChange={(e) => setText({ background: e.target.checked ? "#000000" : null }, "bg-on")} />
        {layer.background != null && (
          <input type="color" aria-label="Cor do fundo do texto" value={layer.background.slice(0, 7)} onChange={(e) => setText({ background: e.target.value }, "bg")} />
        )}
      </label>
      <label className="field field--row">
        <span>Sombra</span>
        <input type="checkbox" checked={layer.shadow} onChange={(e) => setText({ shadow: e.target.checked }, "shadow")} />
      </label>
      <Slider label="Entrelinha" min={0.7} max={2.5} step={0.05} value={layer.line_height} format={(v) => v.toFixed(2)} onChange={(v) => setText({ line_height: v }, "lh")} />
      <Slider label="Espaço" min={-10} max={60} step={1} value={layer.letter_spacing} format={(v) => `${v}`} onChange={(v) => setText({ letter_spacing: v }, "ls")} />
    </Group>
  );
}

function ShapeControls({ layer, set }: { layer: ShapeLayer; set: SetFn }) {
  const setShape = (patch: Partial<ShapeLayer>, k: string) => set(patch as Partial<Layer>, k);
  return (
    <Group title={layer.shape === "ellipse" ? "Círculo" : "Retângulo"}>
      <label className="field field--row">
        <span>Preenchimento</span>
        <input type="checkbox" checked={layer.fill != null} onChange={(e) => setShape({ fill: e.target.checked ? "#2264FC" : null }, "fill-on")} />
        {layer.fill != null && <input type="color" aria-label="Cor de preenchimento" value={layer.fill.slice(0, 7)} onChange={(e) => setShape({ fill: e.target.value }, "fill")} />}
      </label>
      <label className="field field--row">
        <span>Contorno</span>
        <input
          type="checkbox"
          checked={layer.stroke != null && layer.stroke_width > 0}
          onChange={(e) => setShape(e.target.checked ? { stroke: "#FFFFFF", stroke_width: Math.max(4, layer.stroke_width) } : { stroke: null, stroke_width: 0 }, "stroke-on")}
        />
        {layer.stroke != null && layer.stroke_width > 0 && (
          <input type="color" aria-label="Cor do contorno" value={layer.stroke.slice(0, 7)} onChange={(e) => setShape({ stroke: e.target.value }, "stroke")} />
        )}
      </label>
      {layer.stroke != null && layer.stroke_width > 0 && (
        <Slider label="Espessura" min={1} max={80} step={1} value={layer.stroke_width} onChange={(v) => setShape({ stroke_width: v }, "sw")} />
      )}
      {layer.shape === "rect" && (
        <Slider label="Cantos" min={0} max={Math.round(Math.min(layer.width, layer.height) / 2)} step={1} value={layer.radius} onChange={(v) => setShape({ radius: v }, "radius")} />
      )}
    </Group>
  );
}

function ImageControls({ layer, set }: { layer: ImageLayer; set: SetFn }) {
  const setImage = (patch: Partial<ImageLayer>, k: string) => set(patch as Partial<Layer>, k);
  const adj = layer.adjustments;
  return (
    <Group title="Imagem">
      <label className="field">
        <span>Encaixe</span>
        <select value={layer.fit} onChange={(e) => setImage({ fit: e.target.value as ImageLayer["fit"] }, "fit")}>
          <option value="cover">Preencher a caixa (corta as sobras)</option>
          <option value="contain">Mostrar inteira</option>
          <option value="fill">Esticar</option>
        </select>
      </label>
      <div className="row">
        <Toggle label="Espelhar" pressed={layer.flip_x} onClick={() => setImage({ flip_x: !layer.flip_x }, "flip")}><FlipHorizontal size={16} /></Toggle>
      </div>
      <Slider label="Cantos" min={0} max={Math.round(Math.min(layer.width, layer.height) / 2)} step={1} value={layer.radius} onChange={(v) => setImage({ radius: v }, "radius")} />
      <Slider label="Brilho" min={-1} max={1} step={0.01} value={adj.brightness} format={(v) => v.toFixed(2)} onChange={(v) => setImage({ adjustments: { ...adj, brightness: v } }, "bri")} />
      <Slider label="Contraste" min={0} max={3} step={0.01} value={adj.contrast} format={pct} onChange={(v) => setImage({ adjustments: { ...adj, contrast: v } }, "con")} />
      <Slider label="Saturação" min={0} max={3} step={0.01} value={adj.saturation} format={pct} onChange={(v) => setImage({ adjustments: { ...adj, saturation: v } }, "sat")} />
    </Group>
  );
}
