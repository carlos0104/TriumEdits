// One renderer for the editor preview and for the exported PNG/JPG, so the file
// always matches what was on screen.
import { HAS_BOLD } from "./fonts";
import type { DesignDoc, ImageLayer, Layer, ShapeLayer, TextLayer } from "./document";

export type ImageSource = CanvasImageSource & { width: number; height: number };
export type ImageMap = Map<string, ImageSource>;

export function fontSpec(layer: TextLayer): string {
  const weight = layer.bold && HAS_BOLD.has(layer.font_family) ? 700 : 400;
  return `${layer.italic ? "italic " : ""}${weight} ${layer.font_size}px "${layer.font_family}"`;
}

type Measure = (text: string) => number;

/** Break text into lines that fit `width`, keeping the author's line breaks. */
export function wrapText(text: string, width: number, measure: Measure): string[] {
  const lines: string[] = [];
  for (const paragraph of text.split("\n")) {
    const words = paragraph.split(/\s+/).filter(Boolean);
    if (!words.length) {
      lines.push("");
      continue;
    }
    let line = "";
    for (const word of words) {
      const candidate = line ? `${line} ${word}` : word;
      if (!line || measure(candidate) <= width) {
        line = candidate;
        continue;
      }
      lines.push(line);
      line = word;
    }
    // A single word wider than the box is split by characters.
    while (measure(line) > width && line.length > 1) {
      let cut = line.length - 1;
      while (cut > 1 && measure(line.slice(0, cut)) > width) cut -= 1;
      lines.push(line.slice(0, cut));
      line = line.slice(cut);
    }
    lines.push(line);
  }
  return lines;
}

function roundedRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  const radius = Math.max(0, Math.min(r, w / 2, h / 2));
  ctx.beginPath();
  if (radius === 0) ctx.rect(x, y, w, h);
  else ctx.roundRect(x, y, w, h, radius);
}

function drawImage(ctx: CanvasRenderingContext2D, layer: ImageLayer, image: ImageSource | undefined) {
  const { width: w, height: h } = layer;
  roundedRect(ctx, -w / 2, -h / 2, w, h, layer.radius);
  ctx.save();
  ctx.clip();
  if (!image || !image.width || !image.height) {
    ctx.fillStyle = "#2a2236";
    ctx.fill();
    ctx.restore();
    return;
  }
  const { brightness, contrast, saturation } = layer.adjustments;
  if (brightness !== 0 || contrast !== 1 || saturation !== 1) {
    ctx.filter = `brightness(${1 + brightness}) contrast(${contrast}) saturate(${saturation})`;
  }
  if (layer.flip_x) ctx.scale(-1, 1);
  const iw = image.width;
  const ih = image.height;
  if (layer.fit === "fill") {
    ctx.drawImage(image, -w / 2, -h / 2, w, h);
  } else {
    const scale = layer.fit === "cover" ? Math.max(w / iw, h / ih) : Math.min(w / iw, h / ih);
    const dw = iw * scale;
    const dh = ih * scale;
    ctx.drawImage(image, -dw / 2, -dh / 2, dw, dh);
  }
  ctx.restore();
}

function drawShape(ctx: CanvasRenderingContext2D, layer: ShapeLayer) {
  const { width: w, height: h } = layer;
  if (layer.shape === "ellipse") {
    ctx.beginPath();
    ctx.ellipse(0, 0, w / 2, h / 2, 0, 0, Math.PI * 2);
  } else {
    roundedRect(ctx, -w / 2, -h / 2, w, h, layer.radius);
  }
  if (layer.fill) {
    ctx.fillStyle = layer.fill;
    ctx.fill();
  }
  if (layer.stroke && layer.stroke_width > 0) {
    ctx.strokeStyle = layer.stroke;
    ctx.lineWidth = layer.stroke_width;
    ctx.stroke();
  }
}

export function layoutText(ctx: CanvasRenderingContext2D, layer: TextLayer): string[] {
  ctx.font = fontSpec(layer);
  if ("letterSpacing" in ctx) ctx.letterSpacing = `${layer.letter_spacing}px`;
  const text = layer.uppercase ? layer.text.toLocaleUpperCase("pt-BR") : layer.text;
  return wrapText(text, layer.width, (t) => ctx.measureText(t).width);
}

function drawText(ctx: CanvasRenderingContext2D, layer: TextLayer) {
  const { width: w, height: h } = layer;
  if (layer.background) {
    ctx.fillStyle = layer.background;
    const pad = layer.font_size * 0.25;
    roundedRect(ctx, -w / 2 - pad, -h / 2 - pad, w + pad * 2, h + pad * 2, layer.font_size * 0.2);
    ctx.fill();
  }
  const lines = layoutText(ctx, layer);
  const lineHeight = layer.font_size * layer.line_height;
  const blockHeight = lines.length * lineHeight;
  ctx.fillStyle = layer.color;
  ctx.textBaseline = "middle";
  ctx.textAlign = layer.align;
  if (layer.shadow) {
    ctx.shadowColor = "rgba(0, 0, 0, 0.55)";
    ctx.shadowBlur = layer.font_size * 0.18;
    ctx.shadowOffsetY = layer.font_size * 0.06;
  }
  const x = layer.align === "left" ? -w / 2 : layer.align === "right" ? w / 2 : 0;
  let y = -blockHeight / 2 + lineHeight / 2;
  for (const line of lines) {
    ctx.fillText(line, x, y);
    y += lineHeight;
  }
}

function drawLayer(ctx: CanvasRenderingContext2D, layer: Layer, images: ImageMap) {
  ctx.save();
  ctx.globalAlpha = layer.opacity;
  ctx.translate(layer.x + layer.width / 2, layer.y + layer.height / 2);
  if (layer.rotation) ctx.rotate((layer.rotation * Math.PI) / 180);
  if (layer.type === "image") drawImage(ctx, layer, images.get(layer.asset_id));
  else if (layer.type === "shape") drawShape(ctx, layer);
  else drawText(ctx, layer);
  ctx.restore();
}

/** Draw the whole design at `scale` (1 = the document's own pixels). */
export function drawDesign(ctx: CanvasRenderingContext2D, doc: DesignDoc, images: ImageMap, scale = 1) {
  ctx.save();
  ctx.setTransform(scale, 0, 0, scale, 0, 0);
  ctx.fillStyle = doc.canvas.background;
  ctx.fillRect(0, 0, doc.canvas.width, doc.canvas.height);
  for (const layer of doc.layers) if (!layer.hidden) drawLayer(ctx, layer, images);
  ctx.restore();
}

export type ExportFormat = "png" | "jpeg";

/** Render the design at full size (times `multiplier`) and encode it. */
export async function renderDesign(doc: DesignDoc, images: ImageMap, format: ExportFormat, multiplier = 1, quality = 0.92): Promise<Blob> {
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(doc.canvas.width * multiplier);
  canvas.height = Math.round(doc.canvas.height * multiplier);
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("O navegador não conseguiu criar a imagem.");
  drawDesign(ctx, doc, images, multiplier);
  return new Promise((resolve, reject) =>
    canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("Falha ao gerar a imagem."))), `image/${format}`, quality),
  );
}

/** Load library images for drawing. Same-origin URLs keep the canvas exportable. */
export function loadImage(url: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.decoding = "async";
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error(`Falha ao carregar ${url}`));
    img.src = url;
  });
}
