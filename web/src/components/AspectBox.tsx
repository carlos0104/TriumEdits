import type { AspectRatio } from "../api";

const RATIOS: Record<AspectRatio, [number, number]> = { "9:16": [9, 16], "1:1": [1, 1], "4:5": [4, 5], "16:9": [16, 9] };

/** Shape of the canvas, drawn to scale inside a fixed box. */
export function AspectBox({ ratio, size = 56 }: { ratio: AspectRatio; size?: number }) {
  const [w, h] = RATIOS[ratio];
  const scale = size / Math.max(w, h);
  return (
    <span className="aspect" style={{ width: size, height: size }} aria-hidden="true">
      <span className="aspect__shape" style={{ width: w * scale, height: h * scale }} />
    </span>
  );
}
