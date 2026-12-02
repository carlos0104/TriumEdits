// The official TriumEdits artwork (web/public/brand), cut from the original file with a
// transparent background. It is used as-is and never redrawn. The "-light" files are the
// same artwork with its white parts in the brand navy (#000F39), for the white theme.
import { useTheme } from "../theme";

function useSrc(name: string) {
  return `/brand/${name}${useTheme() === "light" ? "-light" : ""}.png`;
}

/** The play-triangle mark. */
export function Logo({ size = 32 }: { size?: number }) {
  return <img src={useSrc("triumedits-mark")} width={size} height={Math.round(size * 0.977)} alt="" className="logo" />;
}

/** "Trium" in white and "Edits" in blue, as in the logo. */
export function Wordmark({ height = 20 }: { height?: number }) {
  return <img src={useSrc("triumedits-wordmark")} height={height} width={Math.round(height * 6.49)} alt="TriumEdits" className="wordmark" />;
}

/** Mark over wordmark, for the sign-in screen. */
export function Lockup({ width = 220 }: { width?: number }) {
  return <img src={useSrc("triumedits-logo")} width={width} height={Math.round(width * 0.541)} alt="TriumEdits" className="lockup" />;
}
