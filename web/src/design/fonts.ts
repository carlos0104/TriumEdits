// Open-licensed (OFL) fonts bundled with the app, so the canvas draws the same
// letters on every computer. Keep in sync with backend/trium/design_format.py.
import "@fontsource/inter/400.css";
import "@fontsource/inter/700.css";
import "@fontsource/montserrat/400.css";
import "@fontsource/montserrat/700.css";
import "@fontsource/poppins/400.css";
import "@fontsource/poppins/700.css";
import "@fontsource/oswald/400.css";
import "@fontsource/oswald/700.css";
import "@fontsource/bebas-neue/400.css";
import "@fontsource/playfair-display/400.css";
import "@fontsource/playfair-display/700.css";
import "@fontsource/lora/400.css";
import "@fontsource/lora/700.css";
import "@fontsource/pacifico/400.css";

export const FONTS = ["Inter", "Montserrat", "Poppins", "Oswald", "Bebas Neue", "Playfair Display", "Lora", "Pacifico"] as const;
export type FontFamily = (typeof FONTS)[number];

/** Fonts with a real bold face; the others are drawn at their only weight. */
export const HAS_BOLD = new Set<FontFamily>(["Inter", "Montserrat", "Poppins", "Oswald", "Playfair Display", "Lora"]);

/** Wait until every bundled face is ready, so a canvas never draws a fallback font. */
export async function loadFonts(): Promise<void> {
  if (typeof document === "undefined" || !("fonts" in document)) return;
  await Promise.all(
    FONTS.flatMap((f) => [`400 32px "${f}"`, ...(HAS_BOLD.has(f) ? [`700 32px "${f}"`] : [])]).map((spec) =>
      document.fonts.load(spec, "ÁáÇçÃãÉéÕõ Aa").catch(() => []),
    ),
  );
}
