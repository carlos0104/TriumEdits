import { useEffect, useState } from "react";
import { Download, Loader2, Share2 } from "lucide-react";
import { api, ApiError, type ExportItem, type Quality } from "../api";
import { Modal } from "../components/Modal";
import { formatBytes, formatDuration, formatWhen } from "../format";
import { useApi } from "../hooks";

type Props = { projectId: string; aspectRatio: string; beforeExport: () => Promise<boolean>; onClose: () => void };

type Preset = { id: string; label: string; aspect_ratios: string[]; tip: string; compatible: boolean | null };
type Preview = { width: number; height: number; fps: number; summary: string; duration_seconds: number; estimated_bytes: number | null };
type Settings = {
  preset: string | null;
  format: "mp4" | "webm";
  quality: string | null;
  long_side: number | null;
  fps: number | null;
  video_bitrate_kbps: number | null;
  audio: boolean;
  audio_bitrate_kbps: number | null;
};

const STAGES: Record<string, string> = { prepare: "Preparando", render: "Renderizando", library: "Salvando na biblioteca" };
const EMPTY: Settings = { preset: null, format: "mp4", quality: null, long_side: null, fps: null, video_bitrate_kbps: null, audio: true, audio_bitrate_kbps: null };

/** Share the exported file with the phone's share sheet (WhatsApp, Instagram…) when the browser supports it. */
async function shareFile(url: string, name: string, mime: string): Promise<"shared" | "unsupported"> {
  const response = await fetch(url, { credentials: "same-origin" });
  const file = new File([await response.blob()], name, { type: mime });
  if (!navigator.canShare?.({ files: [file] })) return "unsupported";
  await navigator.share({ files: [file], title: name });
  return "shared";
}

export function ExportDialog({ projectId, aspectRatio, beforeExport, onClose }: Props) {
  const presets = useApi((signal) => api<Preset[]>(`/export-presets?aspect_ratio=${encodeURIComponent(aspectRatio)}`, { signal }), [aspectRatio]);
  const qualities = useApi((signal) => api<Quality[]>("/export-qualities", { signal }), []);
  const exports = useApi(
    (signal) => api<ExportItem[]>(`/projects/${projectId}/exports`, { signal }),
    [projectId],
    (list) => list.some((e) => e.job && (e.job.status === "queued" || e.job.status === "running")),
  );
  const [settings, setSettings] = useState<Settings>(EMPTY);
  const [advanced, setAdvanced] = useState(false);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  const set = (patch: Partial<Settings>) => setSettings((s) => ({ ...s, ...patch }));

  // Pick the first preset that fits the project, once the list arrives.
  useEffect(() => {
    const first = presets.data?.find((p) => p.compatible);
    if (first) setSettings((s) => (s.preset === null ? { ...s, preset: first.id } : s));
  }, [presets.data]);

  // The server resolves the final numbers; show them before exporting.
  useEffect(() => {
    const controller = new AbortController();
    const timer = setTimeout(() => {
      api<Preview>(`/projects/${projectId}/exports/preview`, { method: "POST", json: settings, signal: controller.signal })
        .then((p) => {
          setPreview(p);
          setError("");
        })
        .catch((err) => {
          if (controller.signal.aborted) return;
          setPreview(null);
          setError(err instanceof ApiError ? err.message : "Configuração inválida.");
        });
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [projectId, settings]);

  async function start() {
    setBusy(true);
    setError("");
    try {
      if (!(await beforeExport())) {
        setError("Salve o projeto antes de exportar.");
        return;
      }
      await api(`/projects/${projectId}/exports`, { method: "POST", json: settings });
      exports.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao iniciar a exportação.");
    } finally {
      setBusy(false);
    }
  }

  async function share(item: ExportItem) {
    if (!item.asset) return;
    setNotice("");
    try {
      const result = await shareFile(item.asset.content_url, item.asset.original_filename ?? "video.mp4", item.asset.mime_type);
      if (result === "unsupported") setNotice("Este navegador não compartilha arquivos. Baixe o vídeo e envie pelo app da rede.");
    } catch (err) {
      if ((err as DOMException)?.name !== "AbortError") setNotice("Não foi possível abrir o compartilhamento.");
    }
  }

  const numberOrNull = (value: string) => (value === "" ? null : Number(value));

  return (
    <Modal title="Exportar vídeo" onClose={onClose} wide>
      <div className="stack">
        <fieldset className="preset-grid">
          <legend>Para onde vai o vídeo</legend>
          {(presets.data ?? []).map((p) => (
            <label key={p.id} className={`ratio${settings.preset === p.id ? " ratio--active" : ""}${p.compatible ? "" : " ratio--disabled"}`} title={p.compatible ? p.tip : `Para projetos ${p.aspect_ratios.join(" ou ")}`}>
              <input type="radio" name="preset" checked={settings.preset === p.id} disabled={!p.compatible} onChange={() => set({ preset: p.id })} />
              <span>
                <strong>{p.label}</strong>
                <span className="muted small"> {p.compatible ? p.tip : `só ${p.aspect_ratios.join(" ou ")}`}</span>
              </span>
            </label>
          ))}
          <label className={`ratio${settings.preset === null ? " ratio--active" : ""}`}>
            <input type="radio" name="preset" checked={settings.preset === null} onChange={() => set({ preset: null })} />
            <span><strong>Personalizado</strong> <span className="muted small">só as escolhas abaixo</span></span>
          </label>
        </fieldset>

        <button type="button" className="link-button" onClick={() => setAdvanced((a) => !a)} aria-expanded={advanced}>
          {advanced ? "Esconder ajustes" : "Ajustar formato, resolução, FPS, bitrate e áudio"}
        </button>
        {advanced && (
          <div className="export-grid">
            <label className="field">
              <span>Formato</span>
              <select value={settings.format} onChange={(e) => set({ format: e.target.value as Settings["format"] })}>
                <option value="mp4">MP4 (H.264 + AAC) · abre em todo lugar</option>
                <option value="webm">WebM (VP9 + Opus) · menor, para web</option>
              </select>
            </label>
            <label className="field">
              <span>Qualidade</span>
              <select value={settings.quality ?? ""} onChange={(e) => set({ quality: e.target.value || null })}>
                <option value="">Do preset</option>
                {(qualities.data ?? []).map((q) => <option key={q.id} value={q.id}>{q.label}</option>)}
              </select>
            </label>
            <label className="field">
              <span>Resolução (lado maior)</span>
              <select value={settings.long_side ?? ""} onChange={(e) => set({ long_side: numberOrNull(e.target.value) })}>
                <option value="">Do preset / projeto</option>
                <option value="1920">1920 px (Full HD)</option>
                <option value="1280">1280 px (HD)</option>
                <option value="854">854 px</option>
                <option value="640">640 px</option>
              </select>
            </label>
            <label className="field">
              <span>FPS</span>
              <select value={settings.fps ?? ""} onChange={(e) => set({ fps: numberOrNull(e.target.value) })}>
                <option value="">Do preset / projeto</option>
                {[24, 25, 30, 60].map((f) => <option key={f} value={f}>{f}</option>)}
              </select>
            </label>
            <label className="field">
              <span>Bitrate de vídeo</span>
              <select value={settings.video_bitrate_kbps ?? ""} onChange={(e) => set({ video_bitrate_kbps: numberOrNull(e.target.value) })}>
                <option value="">Automático (qualidade constante)</option>
                {[1500, 2500, 4000, 6000, 8000, 12000].map((b) => <option key={b} value={b}>{b / 1000} Mbps</option>)}
              </select>
            </label>
            <label className="field">
              <span>Áudio</span>
              <select
                value={settings.audio ? String(settings.audio_bitrate_kbps ?? "") : "off"}
                onChange={(e) => (e.target.value === "off" ? set({ audio: false }) : set({ audio: true, audio_bitrate_kbps: numberOrNull(e.target.value) }))}
              >
                <option value="">Do preset</option>
                {[96, 128, 192, 256].map((b) => <option key={b} value={b}>{b} kbps</option>)}
                <option value="off">Sem áudio</option>
              </select>
            </label>
          </div>
        )}

        <div className="export-preview" role="status" aria-label="Prévia das configurações">
          {preview ? (
            <>
              <strong>{preview.summary}</strong>
              <span className="muted small">
                Duração {formatDuration(preview.duration_seconds)}
                {preview.estimated_bytes != null && ` · tamanho estimado ${formatBytes(preview.estimated_bytes)}`}
              </span>
            </>
          ) : (
            <span className="muted small">Calculando…</span>
          )}
        </div>
        <p className="muted small">
          O vídeo exportado também fica na sua Biblioteca. Legendas separadas:{" "}
          <a href={`/api/v2/projects/${projectId}/captions.srt`}>SRT</a> · <a href={`/api/v2/projects/${projectId}/captions.vtt`}>VTT</a>
        </p>
        {error && <p role="alert" className="form-error">{error}</p>}
        <div className="row row--end">
          <button type="button" className="button button--primary" onClick={() => void start()} disabled={busy || !preview}>
            {busy && <Loader2 size={16} className="spin" aria-hidden="true" />} Exportar {settings.format === "webm" ? "WebM" : "MP4"}
          </button>
        </div>
        {notice && <p className="small muted" role="status">{notice}</p>}
        {(exports.data?.length ?? 0) > 0 && (
          <section aria-label="Exportações" className="stack">
            <h3 className="small muted">Exportações deste projeto</h3>
            <ul className="exports">
              {exports.data!.map((e) => (
                <li key={e.id}>
                  <div className="stack-tight">
                    <span><strong>Versão {e.revision}</strong> <span className="muted small">· {formatWhen(e.created_at)}</span></span>
                    {e.summary && <span className="muted small">{e.summary}</span>}
                  </div>
                  {e.job?.status === "succeeded" && e.asset ? (
                    <span className="row">
                      <button type="button" className="button" onClick={() => void share(e)}>
                        <Share2 size={16} aria-hidden="true" /> Compartilhar
                      </button>
                      <a className="button" href={`${e.asset.content_url}?download=1`}>
                        <Download size={16} aria-hidden="true" /> Baixar ({formatBytes(e.asset.size_bytes)})
                      </a>
                    </span>
                  ) : e.job?.status === "failed" ? (
                    <span className="bad small">{e.job.error_message}</span>
                  ) : (
                    <span className="row small">
                      <Loader2 size={14} className="spin" aria-hidden="true" />
                      {STAGES[e.job?.stage ?? ""] ?? "Na fila"}
                      <progress max={1} value={e.job?.progress ?? 0} aria-label="Progresso da exportação" />
                    </span>
                  )}
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </Modal>
  );
}
