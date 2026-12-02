import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { AlertTriangle, ArrowLeft, Check, Loader2, Redo2, Undo2, Upload } from "lucide-react";
import { api, type Asset, type AssetPage, type Project } from "../api";
import { useApi } from "../hooks";
import { useHistory } from "../editor/history";
import { useAutosave, type SaveState } from "../editor/useAutosave";
import { DesignExportDialog } from "./DesignExportDialog";
import { DesignInspector } from "./DesignInspector";
import { ElementsPanel } from "./ElementsPanel";
import { Stage } from "./Stage";
import { addImage, addShape, addText, duplicateLayer, findLayer, removeLayer, updateLayer, type DesignDoc } from "./document";
import { loadFonts } from "./fonts";
import { loadImage, type ImageMap } from "./render";

export function DesignEditorPage() {
  const { id = "" } = useParams();
  const project = useApi((signal) => api<Project>(`/projects/${id}`, { signal }), [id]);
  const library = useApi((signal) => api<AssetPage>("/media?kind=image&limit=200", { signal }), []);

  if (project.error) {
    return (
      <div className="page">
        <p role="alert" className="form-error">{project.error}</p>
        <Link to="/projetos">Voltar aos projetos</Link>
      </div>
    );
  }
  if (!project.data || !library.data) return <div className="page"><p className="muted">Abrindo o editor de artes…</p></div>;
  return <DesignEditor project={project.data} library={library.data.items} />;
}

const SAVE_LABELS: Record<SaveState, string> = {
  saved: "Salvo",
  dirty: "Alterações não salvas",
  saving: "Salvando…",
  error: "Erro ao salvar",
  conflict: "Conflito",
};

function DesignEditor({ project, library }: { project: Project; library: Asset[] }) {
  const history = useHistory<DesignDoc>(project.document as unknown as DesignDoc);
  const { doc, commit } = history;
  const autosave = useAutosave(project.id, doc, history.version, project.revision);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [images, setImages] = useState<ImageMap>(() => new Map());
  const [fontsReady, setFontsReady] = useState(false);
  const [exporting, setExporting] = useState(false);
  const textRef = useRef<HTMLTextAreaElement>(null);
  const assets = useMemo(() => new Map(library.map((a) => [a.id, a])), [library]);

  useEffect(() => {
    void loadFonts().then(() => setFontsReady(true));
  }, []);

  // Load every image the design uses; the canvas redraws as each one arrives.
  const neededIds = useMemo(
    () => [...new Set(doc.layers.flatMap((l) => (l.type === "image" ? [l.asset_id] : [])))],
    [doc.layers],
  );
  const requested = useRef(new Set<string>());
  useEffect(() => {
    for (const assetId of neededIds) {
      const asset = assets.get(assetId);
      if (!asset || requested.current.has(assetId)) continue;
      requested.current.add(assetId);
      loadImage(asset.content_url)
        .then((img) => setImages((prev) => new Map(prev).set(assetId, img)))
        .catch(() => requested.current.delete(assetId));
    }
  }, [neededIds, assets]);
  const missingImages = neededIds.filter((assetId) => !images.has(assetId)).length;

  const select = useCallback((layerId: string | null) => setSelectedId(layerId), []);

  const deleteSelected = useCallback(() => {
    if (!selectedId) return;
    commit(removeLayer(doc, selectedId));
    setSelectedId(null);
  }, [doc, selectedId, commit]);

  const duplicateSelected = useCallback(() => {
    if (!selectedId) return;
    const result = duplicateLayer(doc, selectedId);
    if (result) {
      commit(result.doc);
      setSelectedId(result.id);
    }
  }, [doc, selectedId, commit]);

  function addTextPreset(preset: "title" | "subtitle" | "body") {
    const u = Math.min(doc.canvas.width, doc.canvas.height);
    const sizes = { title: 0.11, subtitle: 0.065, body: 0.04 };
    const font_size = Math.round(u * sizes[preset]);
    const text = { title: "Adicione um título", subtitle: "Adicione um subtítulo", body: "Adicione um texto" }[preset];
    const result = addText(doc, { text, font_size, bold: preset !== "body", height: font_size * 1.4 });
    commit(result.doc);
    setSelectedId(result.id);
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (target.closest("input, textarea, select, [contenteditable]")) return;
      const mod = e.ctrlKey || e.metaKey;
      const k = e.key.toLowerCase();
      if (mod && k === "z") {
        e.preventDefault();
        if (e.shiftKey) history.redo();
        else history.undo();
      } else if (mod && k === "y") {
        e.preventDefault();
        history.redo();
      } else if (mod && k === "s") {
        e.preventDefault();
        void autosave.save();
      } else if (mod && k === "d") {
        e.preventDefault();
        duplicateSelected();
      } else if (e.key === "Delete" || e.key === "Backspace") {
        deleteSelected();
      } else if (e.key === "Escape") {
        setSelectedId(null);
      } else if (e.key.startsWith("Arrow") && selectedId) {
        const layer = findLayer(doc, selectedId);
        if (!layer || layer.locked) return;
        e.preventDefault();
        const step = e.shiftKey ? 10 : 1;
        const dx = e.key === "ArrowLeft" ? -step : e.key === "ArrowRight" ? step : 0;
        const dy = e.key === "ArrowUp" ? -step : e.key === "ArrowDown" ? step : 0;
        commit(updateLayer(doc, selectedId, { x: layer.x + dx, y: layer.y + dy }), `nudge-${selectedId}`);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [history, autosave, deleteSelected, duplicateSelected, selectedId, doc, commit]);

  const SaveIcon = autosave.state === "saving" ? Loader2 : autosave.state === "saved" ? Check : AlertTriangle;

  return (
    <div className="editor design-editor">
      <header className="editor__bar">
        <Link to={`/projetos/${project.id}`} className="icon-button" aria-label="Voltar ao projeto">
          <ArrowLeft size={18} />
        </Link>
        <h1 className="editor__title truncate">{project.title}</h1>
        <button type="button" className="icon-button" onClick={history.undo} disabled={!history.canUndo} aria-label="Desfazer" title="Desfazer (Ctrl+Z)">
          <Undo2 size={18} />
        </button>
        <button type="button" className="icon-button" onClick={history.redo} disabled={!history.canRedo} aria-label="Refazer" title="Refazer (Ctrl+Shift+Z)">
          <Redo2 size={18} />
        </button>
        <span className={`save-state save-state--${autosave.state}`} role="status">
          <SaveIcon size={14} className={autosave.state === "saving" ? "spin" : undefined} aria-hidden="true" />
          <span className="save-state__label">{SAVE_LABELS[autosave.state]}</span>
        </span>
        <button type="button" className="button button--primary" onClick={() => setExporting(true)} disabled={!fontsReady}>
          <Upload size={16} aria-hidden="true" /> Exportar
        </button>
      </header>
      {exporting && (
        <DesignExportDialog title={project.title} doc={doc} images={images} missingImages={missingImages} onClose={() => setExporting(false)} />
      )}
      {(autosave.state === "conflict" || autosave.state === "error") && (
        <div className="editor__banner" role="alert">
          {autosave.message}{" "}
          {autosave.state === "conflict" ? (
            <button type="button" className="link-button" onClick={() => window.location.reload()}>Recarregar a versão mais nova</button>
          ) : (
            <button type="button" className="link-button" onClick={() => void autosave.save()}>Tentar de novo</button>
          )}
        </div>
      )}

      <aside className="editor__media" aria-label="Elementos">
        <ElementsPanel
          assets={library}
          onAddImage={(asset) => {
            const result = addImage(doc, asset);
            commit(result.doc);
            setSelectedId(result.id);
          }}
          onAddText={addTextPreset}
          onAddShape={(shape) => {
            const result = addShape(doc, shape);
            commit(result.doc);
            setSelectedId(result.id);
          }}
          onTemplate={(template) => {
            commit(template.apply(doc));
            setSelectedId(null);
          }}
        />
      </aside>

      <section className="editor__preview design-editor__stage" aria-label="Arte">
        <Stage
          doc={doc}
          images={images}
          fontsReady={fontsReady}
          selectedId={selectedId}
          onSelect={select}
          onChange={commit}
          onEditText={(layerId) => {
            setSelectedId(layerId);
            requestAnimationFrame(() => textRef.current?.select());
          }}
        />
      </section>

      <aside className="editor__inspector" aria-label="Propriedades">
        <DesignInspector
          doc={doc}
          selectedId={selectedId}
          onSelect={select}
          onChange={commit}
          onDuplicate={duplicateSelected}
          onDelete={deleteSelected}
          textRef={textRef}
        />
      </aside>
    </div>
  );
}
