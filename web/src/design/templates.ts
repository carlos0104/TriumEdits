// Starting layouts. They hold only shapes and placeholder text for the user to
// replace; nothing here pretends to be real content.
import { addShape, addText, type DesignDoc } from "./document";

export type Template = { id: string; label: string; apply: (doc: DesignDoc) => DesignDoc };

const unit = (doc: DesignDoc) => Math.min(doc.canvas.width, doc.canvas.height);

export const TEMPLATES: Template[] = [
  {
    id: "promo",
    label: "Promoção",
    apply(doc) {
      const u = unit(doc);
      const { width: w, height: h } = doc.canvas;
      let d: DesignDoc = { ...doc, canvas: { ...doc.canvas, background: "#1E1033" } };
      d = addShape(d, "ellipse", { fill: "#7C3AED", x: w - u * 0.75, y: -u * 0.25, width: u, height: u, opacity: 0.85 }).doc;
      d = addShape(d, "ellipse", { fill: "#EC4899", x: -u * 0.3, y: h - u * 0.55, width: u * 0.8, height: u * 0.8, opacity: 0.8 }).doc;
      d = addText(d, { text: "SUA OFERTA", font_family: "Bebas Neue", font_size: Math.round(u * 0.17), x: w * 0.08, y: h * 0.3, width: w * 0.84, height: u * 0.22, bold: false }).doc;
      d = addText(d, { text: "Escreva aqui os detalhes", font_family: "Poppins", font_size: Math.round(u * 0.05), bold: false, x: w * 0.1, y: h * 0.3 + u * 0.24, width: w * 0.8, height: u * 0.08 }).doc;
      d = addShape(d, "rect", { fill: "#FACC15", radius: u * 0.05, x: w / 2 - u * 0.25, y: h * 0.3 + u * 0.4, width: u * 0.5, height: u * 0.11 }).doc;
      d = addText(d, { text: "Chame no WhatsApp", font_family: "Montserrat", font_size: Math.round(u * 0.04), color: "#1E1033", x: w / 2 - u * 0.25, y: h * 0.3 + u * 0.4, width: u * 0.5, height: u * 0.11 }).doc;
      return d;
    },
  },
  {
    id: "citacao",
    label: "Frase",
    apply(doc) {
      const u = unit(doc);
      const { width: w, height: h } = doc.canvas;
      let d: DesignDoc = { ...doc, canvas: { ...doc.canvas, background: "#F5F0E6" } };
      d = addText(d, { text: "“", font_family: "Playfair Display", font_size: Math.round(u * 0.3), color: "#7C3AED", x: w * 0.1, y: h * 0.18, width: w * 0.8, height: u * 0.2 }).doc;
      d = addText(d, { text: "Escreva aqui a frase que você quer compartilhar", font_family: "Playfair Display", bold: false, italic: true, font_size: Math.round(u * 0.07), color: "#1F1B24", x: w * 0.1, y: h * 0.36, width: w * 0.8, height: u * 0.3 }).doc;
      d = addText(d, { text: "— Nome do autor", font_family: "Lora", bold: false, font_size: Math.round(u * 0.04), color: "#5B5466", x: w * 0.1, y: h * 0.36 + u * 0.34, width: w * 0.8, height: u * 0.06 }).doc;
      return d;
    },
  },
  {
    id: "capa",
    label: "Capa com foto",
    apply(doc) {
      const u = unit(doc);
      const { width: w, height: h } = doc.canvas;
      let d: DesignDoc = { ...doc, canvas: { ...doc.canvas, background: "#0F0B16" } };
      d = addShape(d, "rect", { fill: "#000000", opacity: 0.55, x: 0, y: h * 0.62, width: w, height: h * 0.38 }).doc;
      d = addText(d, { text: "TÍTULO EM DESTAQUE", font_family: "Oswald", font_size: Math.round(u * 0.11), x: w * 0.06, y: h * 0.66, width: w * 0.88, height: u * 0.15, align: "left", shadow: true }).doc;
      d = addText(d, { text: "Adicione uma foto da Biblioteca e mande para trás", font_family: "Inter", bold: false, font_size: Math.round(u * 0.04), color: "#E9E4F5", x: w * 0.06, y: h * 0.66 + u * 0.16, width: w * 0.88, height: u * 0.07, align: "left" }).doc;
      return d;
    },
  },
];
