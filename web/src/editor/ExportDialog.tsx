import { useEffect, useState } from "react";
import { Download, Loader2 } from "lucide-react";
import { api, ApiError, type ExportItem, type Quality } from "../api";
import { Modal } from "../components/Modal";
import { formatBytes, formatWhen } from "../format";
import { useApi } from "../hooks";

type Props = { projectId: string; beforeExport: () => Promise<boolean>; onClose: () => void };

const STAGES: Record<string, string> = { prepare: "Preparando", render: "Renderizando", library: "Salvando na biblioteca" };

export function ExportDialog({ projectId, beforeExport, onClose }: Props) {
  const qualities = useApi((signal) => api<Quality[]>("/export-qualities", { signal }), []);
  const exports = useApi(
    (signal) => api<ExportItem[]>(`/projects/${projectId}/exports`, { signal }),
    [projectId],
    (list) => list.some((e) => e.job && (e.job.status === "queued" || e.job.status === "running")),
  );
  const [quality, setQuality] = useState("padrao");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => setError(""), [quality]);

  async function start() {
    setBusy(true);
    setError("");
    try {
      if (!(await beforeExport())) {
        setError("Salve o projeto antes de exportar.");
        return;
      }
      await api(`/projects/${projectId}/exports`, { method: "POST", json: { quality } });
      exports.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao iniciar a exportação.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Exportar vídeo" onClose={onClose}>
      <div className="stack">
        <fieldset className="quality-picker">
          <legend>Qualidade</legend>
          {(qualities.data ?? []).map((q) => (
            <label key={q.id} className={q.id === quality ? "ratio ratio--active" : "ratio"}>
              <input type="radio" name="quality" value={q.id} checked={q.id === quality} onChange={() => setQuality(q.id)} />
              <span>{q.label}</span>
            </label>
          ))}
        </fieldset>
        <p className="muted small">
          MP4 (H.264 + AAC). O vídeo exportado também fica na sua Biblioteca. Legendas separadas:{" "}
          <a href={`/api/v2/projects/${projectId}/captions.srt`}>SRT</a> · <a href={`/api/v2/projects/${projectId}/captions.vtt`}>VTT</a>
        </p>
        {error && <p role="alert" className="form-error">{error}</p>}
        <div className="row row--end">
          <button type="button" className="button button--primary" onClick={() => void start()} disabled={busy}>
            {busy && <Loader2 size={16} className="spin" aria-hidden="true" />} Exportar MP4
          </button>
        </div>
        {(exports.data?.length ?? 0) > 0 && (
          <section aria-label="Exportações" className="stack">
            <h3 className="small muted">Exportações deste projeto</h3>
            <ul className="exports">
              {exports.data!.map((e) => (
                <li key={e.id}>
                  <div>
                    <strong>Versão {e.revision}</strong> <span className="muted small">· {formatWhen(e.created_at)}</span>
                  </div>
                  {e.job?.status === "succeeded" && e.asset ? (
                    <a className="button" href={`${e.asset.content_url}?download=1`}>
                      <Download size={16} aria-hidden="true" /> Baixar ({formatBytes(e.asset.size_bytes)})
                    </a>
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
