const bytesFmt = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });

export function formatBytes(bytes: number): string {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${bytesFmt.format(value)} ${units[unit]}`;
}

export function formatDuration(seconds: number | null | undefined): string {
  if (seconds == null) return "";
  const total = Math.round(seconds);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const mm = h ? String(m).padStart(2, "0") : String(m);
  return `${h ? `${h}:` : ""}${mm}:${String(s).padStart(2, "0")}`;
}

const relative = new Intl.RelativeTimeFormat("pt-BR", { numeric: "auto" });
const dateFmt = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });

export function formatWhen(iso: string, now: number = Date.now()): string {
  const diff = (new Date(iso).getTime() - now) / 1000;
  const abs = Math.abs(diff);
  if (abs < 60) return "agora";
  if (abs < 3600) return relative.format(Math.round(diff / 60), "minute");
  if (abs < 86400) return relative.format(Math.round(diff / 3600), "hour");
  if (abs < 7 * 86400) return relative.format(Math.round(diff / 86400), "day");
  return dateFmt.format(new Date(iso));
}

export const KIND_LABELS: Record<string, string> = {
  video: "Vídeo",
  image: "Imagem",
  audio: "Áudio",
  font: "Fonte",
  other: "Outro",
};

export const ASPECT_LABELS: Record<string, string> = {
  "9:16": "Vertical 9:16 · Reels, TikTok, Shorts",
  "1:1": "Quadrado 1:1 · Feed",
  "4:5": "Retrato 4:5 · Feed",
  "16:9": "Horizontal 16:9 · YouTube",
};

/** Short description of a project for cards: "Arte · 1:1" or "9:16 · 0:42". */
export function projectMeta(p: { kind: string; aspect_ratio: string; duration_seconds: number }): string {
  if (p.kind === "design") return `Arte · ${p.aspect_ratio}`;
  return `${p.aspect_ratio} · ${p.duration_seconds ? formatDuration(p.duration_seconds) : "vazio"}`;
}
