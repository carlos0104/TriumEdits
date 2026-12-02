import { useState } from "react";
import { Circle, LayoutTemplate, Search, Square, Type } from "lucide-react";
import type { Asset } from "../api";
import { AssetThumb } from "../components/AssetThumb";
import { TEMPLATES, type Template } from "./templates";

type TextPreset = "title" | "subtitle" | "body";

type Props = {
  assets: Asset[];
  onAddImage: (asset: Asset) => void;
  onAddText: (preset: TextPreset) => void;
  onAddShape: (shape: "rect" | "ellipse") => void;
  onTemplate: (template: Template) => void;
};

export function ElementsPanel({ assets, onAddImage, onAddText, onAddShape, onTemplate }: Props) {
  const [tab, setTab] = useState<"elementos" | "fotos">("elementos");
  const [q, setQ] = useState("");
  const images = assets.filter((a) => a.kind === "image" && a.status === "ready" && (!q || a.title.toLowerCase().includes(q.toLowerCase())));

  return (
    <div className="media-panel">
      <div className="chips" role="tablist" aria-label="Painel">
        <button type="button" role="tab" aria-selected={tab === "elementos"} className={tab === "elementos" ? "chip chip--active" : "chip"} onClick={() => setTab("elementos")}>
          Elementos
        </button>
        <button type="button" role="tab" aria-selected={tab === "fotos"} className={tab === "fotos" ? "chip chip--active" : "chip"} onClick={() => setTab("fotos")}>
          Fotos
        </button>
      </div>

      {tab === "elementos" ? (
        <>
          <h2 className="panel-heading"><Type size={16} aria-hidden="true" /> Texto</h2>
          <button type="button" className="button button--block text-preset text-preset--title" onClick={() => onAddText("title")}>Adicionar título</button>
          <button type="button" className="button button--block text-preset text-preset--subtitle" onClick={() => onAddText("subtitle")}>Adicionar subtítulo</button>
          <button type="button" className="button button--block text-preset" onClick={() => onAddText("body")}>Adicionar texto</button>

          <h2 className="panel-heading">Formas</h2>
          <div className="row">
            <button type="button" className="button" onClick={() => onAddShape("rect")}><Square size={16} aria-hidden="true" /> Retângulo</button>
            <button type="button" className="button" onClick={() => onAddShape("ellipse")}><Circle size={16} aria-hidden="true" /> Círculo</button>
          </div>

          <h2 className="panel-heading"><LayoutTemplate size={16} aria-hidden="true" /> Modelos</h2>
          <p className="muted small">Aplica formas e textos de exemplo por cima da arte; troque os textos pelos seus.</p>
          <div className="row row--wrap">
            {TEMPLATES.map((t) => (
              <button key={t.id} type="button" className="button" onClick={() => onTemplate(t)}>{t.label}</button>
            ))}
          </div>
        </>
      ) : (
        <>
          <label className="search">
            <Search size={16} aria-hidden="true" />
            <input type="search" placeholder="Buscar fotos" aria-label="Buscar fotos" value={q} onChange={(e) => setQ(e.target.value)} />
          </label>
          {images.length === 0 ? (
            <p className="muted small">Nenhuma imagem. Envie fotos e logos pela Biblioteca.</p>
          ) : (
            <ul className="media-panel__grid">
              {images.map((a) => (
                <li key={a.id}>
                  <button type="button" className="media-card" onClick={() => onAddImage(a)} title="Adicionar à arte">
                    <AssetThumb asset={a} />
                    <span className="media-card__title">{a.title}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  );
}
