import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { Loader2, Sparkles } from "lucide-react";
import { api, ApiError, type AssetPage, type Job } from "../api";
import { AssetThumb } from "../components/AssetThumb";
import { formatDuration } from "../format";
import { useApi } from "../hooks";

type ReelsResult = { project_ids: string[]; moments: [number, number][]; captions: boolean; warning?: string };

export function ReelsPage() {
  const videos = useApi((signal) => api<AssetPage>("/media?kind=video&limit=200", { signal }), []);
  const [assetId, setAssetId] = useState("");
  const [count, setCount] = useState(3);
  const [seconds, setSeconds] = useState(30);
  const [captions, setCaptions] = useState(true);
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState("");

  const ready = (videos.data?.items ?? []).filter((a) => a.status === "ready" && (a.duration_seconds ?? 0) >= 5);
  const selected = ready.find((a) => a.id === assetId);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      let current = await api<Job>("/reels", { method: "POST", json: { asset_id: assetId, count, seconds, captions } });
      setJob(current);
      while (current.status === "queued" || current.status === "running") {
        await new Promise((r) => setTimeout(r, 2000));
        current = await api<Job>(`/jobs/${current.id}`);
        setJob(current);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao criar os Reels.");
    }
  }

  const running = job && (job.status === "queued" || job.status === "running");
  const result = job?.status === "succeeded" ? (job as Job & { result: ReelsResult }).result : null;

  return (
    <div className="page page--narrow">
      <header className="page__header">
        <div>
          <h1>Reels automáticos</h1>
          <p className="muted">Escolha um vídeo longo: a plataforma acha os trechos com mais energia, corta em 9:16 e legenda.</p>
        </div>
      </header>
      <form className="panel stack" onSubmit={submit}>
        <h2 className="step"><span className="step__n" aria-hidden="true">1</span>Vídeo de origem</h2>
        {ready.length === 0 ? (
          <p className="muted">Envie um vídeo de pelo menos 5 segundos na <Link to="/biblioteca">Biblioteca</Link>.</p>
        ) : (
          <ul className="media-grid media-grid--compact" role="radiogroup" aria-label="Vídeo de origem">
            {ready.map((a) => (
              <li key={a.id}>
                <button type="button" role="radio" aria-checked={a.id === assetId} className={`media-card${a.id === assetId ? " media-card--picked" : ""}`} onClick={() => setAssetId(a.id)}>
                  <AssetThumb asset={a} />
                  <span className="media-card__title">{a.title}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
        <h2 className="step"><span className="step__n" aria-hidden="true">2</span>Como cortar</h2>
        <div className="row">
          <label className="field">
            <span>Quantos Reels</span>
            <input type="number" min={1} max={10} value={count} onChange={(e) => setCount(Number(e.target.value))} />
          </label>
          <label className="field">
            <span>Segundos cada</span>
            <input type="number" min={5} max={90} value={seconds} onChange={(e) => setSeconds(Number(e.target.value))} />
          </label>
          <label className="field field--inline">
            <input type="checkbox" checked={captions} onChange={(e) => setCaptions(e.target.checked)} />
            <span>Legendas automáticas (fala em português)</span>
          </label>
        </div>
        {selected && (selected.duration_seconds ?? 0) < seconds && <p className="form-error">O vídeo tem {formatDuration(selected.duration_seconds)}; escolha menos segundos.</p>}
        {error && <p role="alert" className="form-error">{error}</p>}
        <div className="row row--end">
          <button type="submit" className="button button--primary" disabled={!selected || !!running || (selected.duration_seconds ?? 0) < seconds}>
            {running ? <Loader2 size={16} className="spin" aria-hidden="true" /> : <Sparkles size={16} aria-hidden="true" />} Criar Reels
          </button>
        </div>
      </form>

      {running && (
        <section className="panel" role="status">
          <p>Analisando o vídeo{captions ? " e transcrevendo a fala" : ""}… isso leva alguns instantes por minuto de vídeo.</p>
        </section>
      )}
      {job?.status === "failed" && <p role="alert" className="form-error">{job.error_message}</p>}
      {result && (
        <section className="panel stack" aria-label="Reels criados">
          <h2>{result.project_ids.length} Reels criados</h2>
          {result.warning && <p className="small bad">{result.warning}</p>}
          <ul className="revisions">
            {result.project_ids.map((id, i) => (
              <li key={id}>
                <strong>Reel {i + 1}</strong>
                <span className="muted small">
                  trecho {formatDuration(result.moments[i][0])}–{formatDuration(result.moments[i][1])}
                </span>
                <Link to={`/projetos/${id}/editar`}>Abrir no editor</Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
