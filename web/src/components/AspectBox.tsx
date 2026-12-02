/** Parse "9:16" or "1200×628" into a width/height pair. */
export function parseRatio(ratio: string): [number, number] {
  const [w, h] = ratio.split(/[:×x]/).map(Number);
  return w > 0 && h > 0 ? [w, h] : [1, 1];
}

/** Shape of the canvas, drawn to scale inside a fixed box. */
export function AspectBox({ ratio, size = 56 }: { ratio: string; size?: number }) {
  const [w, h] = parseRatio(ratio);
  const scale = size / Math.max(w, h);
  return (
    <span className="aspect" style={{ width: size, height: size }} aria-hidden="true">
      <span className="aspect__shape" style={{ width: w * scale, height: h * scale }} />
    </span>
  );
}
