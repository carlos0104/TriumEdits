import { AlertTriangle, FileQuestion, Image, Loader2, Music, Type, Video } from "lucide-react";
import type { Asset } from "../api";
import { formatDuration } from "../format";

const ICONS = { video: Video, image: Image, audio: Music, font: Type, other: FileQuestion };

export function AssetThumb({ asset }: { asset: Asset }) {
  const Icon = ICONS[asset.kind] ?? FileQuestion;
  return (
    <div className="thumb">
      {asset.thumbnail_url ? (
        <img src={asset.thumbnail_url} alt="" loading="lazy" />
      ) : (
        <Icon size={32} aria-hidden="true" className="thumb__icon" />
      )}
      <span className="thumb__kind" aria-hidden="true">
        <Icon size={14} />
      </span>
      {asset.status === "processing" && (
        <span className="thumb__badge">
          <Loader2 size={14} className="spin" aria-hidden="true" /> Processando
        </span>
      )}
      {asset.status === "failed" && (
        <span className="thumb__badge thumb__badge--bad">
          <AlertTriangle size={14} aria-hidden="true" /> Falhou
        </span>
      )}
      {asset.status === "ready" && asset.duration_seconds != null && asset.kind !== "image" && (
        <span className="thumb__badge">{formatDuration(asset.duration_seconds)}</span>
      )}
    </div>
  );
}
