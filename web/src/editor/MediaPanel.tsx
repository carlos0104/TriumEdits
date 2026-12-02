import { useState } from "react";
import { Plus, Search } from "lucide-react";
import { AssetThumb } from "../components/AssetThumb";
import type { Asset } from "../api";
import { ASSET_MIME } from "./Timeline";

type Props = { assets: Asset[]; onAdd: (asset: Asset) => void; onAddText: () => void };

const TABS = [
  { kind: "", label: "Tudo" },
  { kind: "video", label: "Vídeos" },
  { kind: "image", label: "Imagens" },
  { kind: "audio", label: "Áudios" },
];

export function MediaPanel({ assets, onAdd, onAddText }: Props) {
  const [kind, setKind] = useState("");
  const [q, setQ] = useState("");
  const visible = assets.filter(
    (a) => a.status === "ready" && (!kind || a.kind === kind) && (!q || a.title.toLowerCase().includes(q.toLowerCase())),
  );
  return (
    <div className="media-panel">
      <button type="button" className="button button--block" onClick={onAddText}>
        <Plus size={16} aria-hidden="true" /> Adicionar texto
      </button>
      <label className="search">
        <Search size={16} aria-hidden="true" />
        <input type="search" placeholder="Buscar na biblioteca" aria-label="Buscar na biblioteca" value={q} onChange={(e) => setQ(e.target.value)} />
      </label>
      <div className="chips" role="group" aria-label="Tipo">
        {TABS.map((t) => (
          <button key={t.kind || "all"} type="button" className={t.kind === kind ? "chip chip--active" : "chip"} aria-pressed={t.kind === kind} onClick={() => setKind(t.kind)}>
            {t.label}
          </button>
        ))}
      </div>
      {visible.length === 0 ? (
        <p className="muted small">Nada aqui. Envie arquivos pela Biblioteca.</p>
      ) : (
        <ul className="media-panel__grid">
          {visible.map((a) => (
            <li key={a.id}>
              <button
                type="button"
                className="media-card"
                draggable
                onDragStart={(e) => {
                  e.dataTransfer.setData(ASSET_MIME, a.id);
                  e.dataTransfer.effectAllowed = "copy";
                }}
                onClick={() => onAdd(a)}
                title="Clique para adicionar no fim, ou arraste para a linha do tempo"
              >
                <AssetThumb asset={a} />
                <span className="media-card__title">{a.title}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
