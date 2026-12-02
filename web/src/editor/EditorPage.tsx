import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import {
  AlertTriangle,
  ArrowLeft,
  Upload,
  Check,
  Loader2,
  Pause,
  Play,
  Redo2,
  Scissors,
  SkipBack,
  Trash2,
  Undo2,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { api, type Asset, type AssetPage, type Project } from "../api";
import { formatDuration } from "../format";
import { useApi } from "../hooks";
import {
  addMediaClip,
  addTextClip,
  docDuration,
  removeClip,
  splitClip,
  updateTrack,
  findClip,
  activeClips,
  type Doc,
} from "./document";
import { useHistory } from "./history";
import { ExportDialog } from "./ExportDialog";
import { Inspector } from "./Inspector";
import { MediaPanel } from "./MediaPanel";
import { Preview } from "./Preview";
import { Timeline } from "./Timeline";
import type { EditorAsset } from "./types";
import { useAutosave, type SaveState } from "./useAutosave";

export function EditorPage() {
  const { id = "" } = useParams();
  const project = useApi((signal) => api<Project>(`/projects/${id}`, { signal }), [id]);
  const library = useApi((signal) => api<AssetPage>("/media?limit=200", { signal }), []);

  if (project.error) {
    return (
      <div className="page">
        <p role="alert" className="form-error">{project.error}</p>
        <Link to="/projetos">Voltar aos projetos</Link>
      </div>
    );
  }
  if (!project.data || !library.data) return <div className="page"><p className="muted">Abrindo o editor…</p></div>;
  return <Editor project={project.data} library={library.data.items} />;
}

const SAVE_LABELS: Record<SaveState, string> = {
  saved: "Salvo",
  dirty: "Alterações não salvas",
  saving: "Salvando…",
  error: "Erro ao salvar",
  conflict: "Conflito",
};

function Editor({ project, library }: { project: Project; library: Asset[] }) {
  const history = useHistory(project.document as unknown as Doc);
  const { doc, commit } = history;
  const autosave = useAutosave(project.id, doc, history.version, project.revision);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [pxPerSec, setPxPerSec] = useState(40);
  const [notice, setNotice] = useState("");
  const [exporting, setExporting] = useState(false);
  const clock = useRef<{ startedAt: number; from: number } | null>(null);

  const assets = useMemo(() => {
    const map = new Map<string, EditorAsset>();
    for (const a of library) {
      map.set(a.id, { id: a.id, kind: a.kind, title: a.title, duration_seconds: a.duration_seconds, width: a.width, height: a.height, content_url: a.content_url, thumbnail_url: a.thumbnail_url, status: a.status });
    }
    return map;
  }, [library]);

  const duration = docDuration(doc);

  // Playback clock: the timeline time drives every media element.
  useEffect(() => {
    if (!playing) {
      clock.current = null;
      return;
    }
    clock.current = { startedAt: performance.now(), from: time >= duration ? 0 : time };
    let raf = 0;
    const tick = () => {
      const c = clock.current!;
      const t = c.from + (performance.now() - c.startedAt) / 1000;
      if (t >= duration) {
        setTime(duration);
        setPlaying(false);
        return;
      }
      setTime(t);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
    // Restart the clock only when play state changes or the user seeks while playing.
  }, [playing]);

  const seek = useCallback(
    (t: number) => {
      const clamped = Math.max(0, Math.min(t, Math.max(duration, 0)));
      setTime(clamped);
      if (clock.current) clock.current = { startedAt: performance.now(), from: clamped };
    },
    [duration],
  );

  const flash = (message: string) => {
    setNotice(message);
    window.setTimeout(() => setNotice(""), 3000);
  };

  function addAsset(asset: Asset, trackId?: string, at?: number) {
    const info = assets.get(asset.id);
    if (!info) return;
    const result = addMediaClip(doc, info, { trackId, at });
    if (!result) return flash("Não há faixa livre para esse tipo de arquivo.");
    commit(result.doc);
    setSelectedId(result.clipId);
  }

  function addText() {
    const result = addTextClip(doc, "Seu texto aqui", { at: time });
    if (!result) return flash("A faixa de legendas está bloqueada.");
    commit(result.doc);
    setSelectedId(result.clipId);
  }

  const splitSelected = useCallback(() => {
    // Split the selected clip, or every unlocked clip under the playhead.
    const targets = selectedId ? [selectedId] : activeClips(doc, time).map((a) => a.clip.id);
    let next = doc;
    let lastRight: string | null = null;
    for (const clipId of targets) {
      const r = splitClip(next, clipId, time);
      if (r) {
        next = r.doc;
        lastRight = r.rightId;
      }
    }
    if (next === doc) return flash("Posicione o cursor sobre um item para dividir.");
    commit(next);
    if (lastRight) setSelectedId(lastRight);
  }, [doc, selectedId, time, commit]);

  const deleteSelected = useCallback(() => {
    if (!selectedId) return;
    const found = findClip(doc, selectedId);
    if (found?.track.locked) return flash("A faixa está bloqueada.");
    commit(removeClip(doc, selectedId));
    setSelectedId(null);
  }, [doc, selectedId, commit]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (target.closest("input, textarea, select, [contenteditable]")) return;
      const mod = e.ctrlKey || e.metaKey;
      if (mod && e.key.toLowerCase() === "z") {
        e.preventDefault();
        if (e.shiftKey) history.redo();
        else history.undo();
      } else if (mod && e.key.toLowerCase() === "y") {
        e.preventDefault();
        history.redo();
      } else if (mod && e.key.toLowerCase() === "s") {
        e.preventDefault();
        void autosave.save();
      } else if (e.key === " ") {
        e.preventDefault();
        setPlaying((p) => !p);
      } else if (e.key === "Delete" || e.key === "Backspace") {
        deleteSelected();
      } else if (e.key.toLowerCase() === "s" && !mod) {
        splitSelected();
      } else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
        const stepSize = e.shiftKey ? 1 : 1 / doc.canvas.fps;
        seek(time + (e.key === "ArrowLeft" ? -stepSize : stepSize));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [history, autosave, deleteSelected, splitSelected, seek, time, doc.canvas.fps]);

  const SaveIcon = autosave.state === "saving" ? Loader2 : autosave.state === "saved" ? Check : AlertTriangle;

  return (
    <div className="editor">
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
        <button type="button" className="button button--primary" onClick={() => setExporting(true)} disabled={duration === 0}>
          <Upload size={16} aria-hidden="true" /> Exportar
        </button>
      </header>
      {exporting && (
        <ExportDialog
          projectId={project.id}
          aspectRatio={doc.canvas.aspect_ratio}
          beforeExport={autosave.save}
          onClose={() => setExporting(false)}
        />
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
      {notice && <div className="editor__notice" role="status">{notice}</div>}

      <aside className="editor__media" aria-label="Mídia">
        <MediaPanel assets={library} onAdd={(a) => addAsset(a)} onAddText={addText} />
      </aside>

      <section className="editor__preview" aria-label="Prévia">
        <Preview doc={doc} assets={assets} time={time} playing={playing} selectedId={selectedId} onSelect={setSelectedId} />
        <div className="transport">
          <button type="button" className="icon-button" onClick={() => seek(0)} aria-label="Voltar ao início">
            <SkipBack size={18} />
          </button>
          <button type="button" className="play-button" onClick={() => setPlaying((p) => !p)} aria-label={playing ? "Pausar" : "Reproduzir"} disabled={duration === 0}>
            {playing ? <Pause size={20} /> : <Play size={20} />}
          </button>
          <span className="transport__time">
            {formatDuration(time)} / {formatDuration(duration)}
          </span>
          <span className="transport__ratio">{doc.canvas.aspect_ratio}</span>
        </div>
      </section>

      <aside className="editor__inspector" aria-label="Propriedades">
        <Inspector doc={doc} selectedId={selectedId} assets={assets} onChange={commit} />
      </aside>

      <section className="editor__timeline" aria-label="Linha do tempo">
        <div className="timeline-tools">
          <button type="button" className="button" onClick={splitSelected} title="Dividir no cursor (S)">
            <Scissors size={16} aria-hidden="true" /> Dividir
          </button>
          <button type="button" className="button" onClick={deleteSelected} disabled={!selectedId} title="Excluir (Delete)">
            <Trash2 size={16} aria-hidden="true" /> Excluir
          </button>
          <span className="spacer" />
          <button type="button" className="icon-button" onClick={() => setPxPerSec((z) => Math.max(5, z / 1.5))} aria-label="Diminuir zoom">
            <ZoomOut size={18} />
          </button>
          <button type="button" className="icon-button" onClick={() => setPxPerSec((z) => Math.min(400, z * 1.5))} aria-label="Aumentar zoom">
            <ZoomIn size={18} />
          </button>
        </div>
        <Timeline
          doc={doc}
          assets={assets}
          time={time}
          pxPerSec={pxPerSec}
          selectedId={selectedId}
          onSelect={setSelectedId}
          onSeek={seek}
          onChange={commit}
          onDropAsset={(assetId, trackId, at) => {
            const asset = library.find((a) => a.id === assetId);
            if (asset) addAsset(asset, trackId, at);
          }}
          onTrackChange={(trackId, patch) => commit(updateTrack(doc, trackId, patch))}
        />
      </section>
    </div>
  );
}
