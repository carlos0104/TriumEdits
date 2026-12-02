// Design document (mirrors backend/trium/design_format.py). Pure functions: every
// edit returns a new document, so undo/redo and autosave work like the video editor.
import type { FontFamily } from "./fonts";

type LayerBase = {
  id: string;
  name?: string;
  x: number;
  y: number;
  width: number;
  height: number;
  rotation: number;
  opacity: number;
  hidden?: boolean;
  locked?: boolean;
};

export type Adjustments = { brightness: number; contrast: number; saturation: number };

export type ImageLayer = LayerBase & {
  type: "image";
  asset_id: string;
  fit: "cover" | "contain" | "fill";
  flip_x: boolean;
  radius: number;
  adjustments: Adjustments;
};

export type TextLayer = LayerBase & {
  type: "text";
  text: string;
  font_family: FontFamily;
  font_size: number;
  bold: boolean;
  italic: boolean;
  color: string;
  align: "left" | "center" | "right";
  line_height: number;
  letter_spacing: number;
  uppercase: boolean;
  background: string | null;
  shadow: boolean;
};

export type ShapeLayer = LayerBase & {
  type: "shape";
  shape: "rect" | "ellipse";
  fill: string | null;
  stroke: string | null;
  stroke_width: number;
  radius: number;
};

export type Layer = ImageLayer | TextLayer | ShapeLayer;

export type DesignDoc = {
  schema_version: 1;
  type: "design";
  canvas: { width: number; height: number; background: string; preset: string | null };
  layers: Layer[];
};

let counter = 0;
export function newId(prefix: string): string {
  counter += 1;
  return `${prefix}-${Date.now().toString(36)}-${counter}`;
}

export const DEFAULT_ADJUSTMENTS: Adjustments = { brightness: 0, contrast: 1, saturation: 1 };

export function findLayer(doc: DesignDoc, id: string | null): Layer | undefined {
  return id ? doc.layers.find((l) => l.id === id) : undefined;
}

function withLayer(doc: DesignDoc, layer: Layer): { doc: DesignDoc; id: string } {
  return { doc: { ...doc, layers: [...doc.layers, layer] }, id: layer.id };
}

/** Image placed to fill the canvas width (or height), centred, keeping its proportions. */
export function addImage(doc: DesignDoc, asset: { id: string; width: number | null; height: number | null; title: string }) {
  const { width: cw, height: ch } = doc.canvas;
  const ratio = asset.width && asset.height ? asset.width / asset.height : 1;
  let width = cw * 0.8;
  let height = width / ratio;
  if (height > ch * 0.8) {
    height = ch * 0.8;
    width = height * ratio;
  }
  return withLayer(doc, {
    id: newId("img"),
    name: asset.title,
    type: "image",
    asset_id: asset.id,
    x: (cw - width) / 2,
    y: (ch - height) / 2,
    width,
    height,
    rotation: 0,
    opacity: 1,
    fit: "cover",
    flip_x: false,
    radius: 0,
    adjustments: { ...DEFAULT_ADJUSTMENTS },
  });
}

export function makeText(doc: DesignDoc, patch: Partial<TextLayer> = {}): TextLayer {
  const { width: cw, height: ch } = doc.canvas;
  const font_size = patch.font_size ?? Math.round(Math.min(cw, ch) * 0.08);
  const width = patch.width ?? cw * 0.8;
  const height = patch.height ?? font_size * 1.6;
  return {
    id: newId("txt"),
    type: "text",
    text: "Seu texto aqui",
    font_family: "Inter",
    font_size,
    bold: true,
    italic: false,
    color: "#FFFFFF",
    align: "center",
    line_height: 1.2,
    letter_spacing: 0,
    uppercase: false,
    background: null,
    shadow: false,
    x: (cw - width) / 2,
    y: (ch - height) / 2,
    width,
    height,
    rotation: 0,
    opacity: 1,
    ...patch,
  };
}

export function addText(doc: DesignDoc, patch: Partial<TextLayer> = {}) {
  return withLayer(doc, makeText(doc, patch));
}

export function addShape(doc: DesignDoc, shape: ShapeLayer["shape"], patch: Partial<ShapeLayer> = {}) {
  const side = Math.min(doc.canvas.width, doc.canvas.height) * 0.4;
  return withLayer(doc, {
    id: newId("shp"),
    type: "shape",
    shape,
    fill: "#2264FC",
    stroke: null,
    stroke_width: 0,
    radius: 0,
    x: (doc.canvas.width - side) / 2,
    y: (doc.canvas.height - side) / 2,
    width: side,
    height: side,
    rotation: 0,
    opacity: 1,
    ...patch,
  });
}

export function updateLayer(doc: DesignDoc, id: string, patch: Partial<Layer>): DesignDoc {
  return { ...doc, layers: doc.layers.map((l) => (l.id === id ? ({ ...l, ...patch } as Layer) : l)) };
}

export function removeLayer(doc: DesignDoc, id: string): DesignDoc {
  return { ...doc, layers: doc.layers.filter((l) => l.id !== id) };
}

export function duplicateLayer(doc: DesignDoc, id: string): { doc: DesignDoc; id: string } | null {
  const index = doc.layers.findIndex((l) => l.id === id);
  if (index < 0) return null;
  const offset = Math.round(Math.min(doc.canvas.width, doc.canvas.height) * 0.03);
  const source = doc.layers[index];
  const copy = { ...source, id: newId(source.type.slice(0, 3)), x: source.x + offset, y: source.y + offset } as Layer;
  const layers = [...doc.layers];
  layers.splice(index + 1, 0, copy);
  return { doc: { ...doc, layers }, id: copy.id };
}

/** Move a layer in the stack: "up"/"down" one step, or to the "top"/"bottom". */
export function reorderLayer(doc: DesignDoc, id: string, where: "up" | "down" | "top" | "bottom"): DesignDoc {
  const index = doc.layers.findIndex((l) => l.id === id);
  if (index < 0) return doc;
  const layers = [...doc.layers];
  const [layer] = layers.splice(index, 1);
  const target =
    where === "top" ? layers.length : where === "bottom" ? 0 : where === "up" ? Math.min(layers.length, index + 1) : Math.max(0, index - 1);
  layers.splice(target, 0, layer);
  return layers.every((l, i) => l === doc.layers[i]) ? doc : { ...doc, layers };
}

/** Align a layer's box to the canvas edges or centre. */
export function alignLayer(doc: DesignDoc, id: string, how: "left" | "hcenter" | "right" | "top" | "vcenter" | "bottom"): DesignDoc {
  const layer = findLayer(doc, id);
  if (!layer) return doc;
  const { width: cw, height: ch } = doc.canvas;
  const patch: Partial<Layer> = {};
  if (how === "left") patch.x = 0;
  if (how === "hcenter") patch.x = (cw - layer.width) / 2;
  if (how === "right") patch.x = cw - layer.width;
  if (how === "top") patch.y = 0;
  if (how === "vcenter") patch.y = (ch - layer.height) / 2;
  if (how === "bottom") patch.y = ch - layer.height;
  return updateLayer(doc, id, patch);
}

/** Snap a moving box to the canvas centre lines and edges when it is within `tolerance` pixels. */
export function snapBox(
  box: { x: number; y: number; width: number; height: number },
  canvas: { width: number; height: number },
  tolerance: number,
): { x: number; y: number; guides: { v: number[]; h: number[] } } {
  const guides = { v: [] as number[], h: [] as number[] };
  const snapAxis = (pos: number, size: number, total: number, out: number[]) => {
    const candidates: [number, number][] = [
      [0, 0],
      [total / 2 - size / 2, total / 2],
      [total - size, total],
    ];
    for (const [target, line] of candidates) {
      if (Math.abs(pos - target) <= tolerance) {
        out.push(line);
        return target;
      }
    }
    return pos;
  };
  return { x: snapAxis(box.x, box.width, canvas.width, guides.v), y: snapAxis(box.y, box.height, canvas.height, guides.h), guides };
}

export function layerLabel(layer: Layer): string {
  if (layer.name) return layer.name;
  if (layer.type === "text") return layer.text.split("\n")[0].slice(0, 40) || "Texto";
  if (layer.type === "shape") return layer.shape === "ellipse" ? "Círculo" : "Retângulo";
  return "Imagem";
}
