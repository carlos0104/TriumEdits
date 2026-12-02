import { describe, expect, it } from "vitest";
import { addImage, addShape, addText, alignLayer, duplicateLayer, removeLayer, reorderLayer, snapBox, updateLayer, type DesignDoc } from "./document";
import { wrapText } from "./render";
import { TEMPLATES } from "./templates";

const blank = (): DesignDoc => ({ schema_version: 1, type: "design", canvas: { width: 1080, height: 1920, background: "#FFFFFF", preset: "story" }, layers: [] });

describe("design document", () => {
  it("places an image centred and keeping its proportions", () => {
    const { doc, id } = addImage(blank(), { id: "a1", width: 2000, height: 1000, title: "foto" });
    const layer = doc.layers.find((l) => l.id === id)!;
    expect(layer.width / layer.height).toBeCloseTo(2);
    expect(layer.x + layer.width / 2).toBeCloseTo(540);
    expect(layer.y + layer.height / 2).toBeCloseTo(960);
  });

  it("reorders, duplicates, aligns and removes layers without touching the input", () => {
    let doc = blank();
    const a = addShape(doc, "rect");
    doc = a.doc;
    const b = addText(doc, { text: "Olá" });
    doc = b.doc;
    const before = doc;
    const moved = reorderLayer(doc, b.id, "bottom");
    expect(moved.layers.map((l) => l.id)).toEqual([b.id, a.id]);
    expect(before.layers.map((l) => l.id)).toEqual([a.id, b.id]);
    expect(reorderLayer(doc, b.id, "top")).toBe(doc);

    const dup = duplicateLayer(doc, a.id)!;
    expect(dup.doc.layers).toHaveLength(3);
    expect(dup.doc.layers[1].id).toBe(dup.id);

    const left = alignLayer(doc, a.id, "left");
    expect(left.layers[0].x).toBe(0);
    const bottom = alignLayer(updateLayer(doc, a.id, { height: 100 }), a.id, "bottom");
    expect(bottom.layers[0].y).toBe(1820);

    expect(removeLayer(doc, a.id).layers.map((l) => l.id)).toEqual([b.id]);
  });

  it("snaps a box to the canvas centre and edges", () => {
    const centred = snapBox({ x: 437, y: 5, width: 200, height: 100 }, { width: 1080, height: 1920 }, 6);
    expect(centred.x).toBe(440);
    expect(centred.y).toBe(0);
    expect(centred.guides).toEqual({ v: [540], h: [0] });
    const free = snapBox({ x: 300, y: 300, width: 200, height: 100 }, { width: 1080, height: 1920 }, 6);
    expect(free).toEqual({ x: 300, y: 300, guides: { v: [], h: [] } });
  });

  it("templates only add shapes and placeholder text", () => {
    for (const t of TEMPLATES) {
      const doc = t.apply(blank());
      expect(doc.layers.length).toBeGreaterThan(0);
      expect(doc.layers.every((l) => l.type !== "image")).toBe(true);
    }
  });
});

describe("text wrapping", () => {
  const measure = (t: string) => t.length * 10;
  it("wraps words to the box and keeps line breaks", () => {
    expect(wrapText("um dois três quatro", 90, measure)).toEqual(["um dois", "três", "quatro"]);
    expect(wrapText("linha 1\n\nlinha 2", 1000, measure)).toEqual(["linha 1", "", "linha 2"]);
  });
  it("splits a word that is wider than the box", () => {
    expect(wrapText("abcdefghij", 40, measure)).toEqual(["abcd", "efgh", "ij"]);
  });
});
