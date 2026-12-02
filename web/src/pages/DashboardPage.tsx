import { useState } from "react";
import { Link } from "react-router";
import { FolderKanban, HardDrive, Images, Loader2, Plus, Upload } from "lucide-react";
import { api, type Dashboard } from "../api";
import { useAuth } from "../auth";
import { AspectBox } from "../components/AspectBox";
import { AssetThumb } from "../components/AssetThumb";
import { NewProjectDialog } from "../components/NewProjectDialog";
import { formatBytes, formatDuration, formatWhen } from "../format";
import { useApi } from "../hooks";
import { HealthPanel } from "../HealthPanel";

const JOB_LABELS: Record<string, string> = { "media.probe": "Analisando arquivo" };

export function DashboardPage() {
  const { user } = useAuth();
  const [creating, setCreating] = useState(false);
  const { data, error } = useApi(
    (signal) => api<Dashboard>("/dashboard", { signal }),
    [],
    (d) => d.active_jobs.length > 0,
  );

  return (
    <div className="page">
      <header className="page__header">
        <div>
          <h1>Olá, {user?.display_name}</h1>
          <p className="muted">O que vamos criar hoje?</p>
        </div>
        <div className="row">
          <Link to="/biblioteca?enviar=1" className="button">
            <Upload size={16} aria-hidden="true" /> Enviar arquivos
          </Link>
          <button type="button" className="button button--primary" onClick={() => setCreating(true)}>
            <Plus size={16} aria-hidden="true" /> Novo projeto
          </button>
        </div>
      </header>

      {error && <p role="alert" className="form-error">{error}</p>}
      {!data && !error && <p className="muted">Carregando…</p>}

      {data && (
        <>
          <section className="stats" aria-label="Resumo">
            <div className="stat">
              <FolderKanban size={20} aria-hidden="true" />
              <strong>{data.totals.projects}</strong>
              <span>{data.totals.projects === 1 ? "projeto" : "projetos"}</span>
            </div>
            <div className="stat">
              <Images size={20} aria-hidden="true" />
              <strong>{data.totals.media}</strong>
              <span>{data.totals.media === 1 ? "arquivo" : "arquivos"} na biblioteca</span>
            </div>
            <div className="stat">
              <HardDrive size={20} aria-hidden="true" />
              <strong>{formatBytes(data.totals.storage_bytes)}</strong>
              <span>armazenados</span>
            </div>
          </section>

          {data.active_jobs.length > 0 && (
            <section className="panel" aria-label="Tarefas em andamento">
              <h2>Em andamento</h2>
              <ul className="jobs">
                {data.active_jobs.map((job) => (
                  <li key={job.id}>
                    <Loader2 size={16} className="spin" aria-hidden="true" />
                    <span>{JOB_LABELS[job.kind] ?? job.kind}</span>
                    <progress max={1} value={job.progress} aria-label="Progresso" />
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section className="section">
            <div className="section__header">
              <h2>Projetos recentes</h2>
              <Link to="/projetos">Ver todos</Link>
            </div>
            {data.recent_projects.length === 0 ? (
              <div className="empty">
                <p>Você ainda não tem projetos.</p>
                <button type="button" className="button button--primary" onClick={() => setCreating(true)}>
                  <Plus size={16} aria-hidden="true" /> Criar o primeiro
                </button>
              </div>
            ) : (
              <ul className="project-grid">
                {data.recent_projects.map((p) => (
                  <li key={p.id}>
                    <Link to={`/projetos/${p.id}`} className="project-card">
                      <AspectBox ratio={p.aspect_ratio} />
                      <span className="project-card__title">{p.title}</span>
                      <span className="muted small">
                        {p.aspect_ratio} · {p.duration_seconds ? formatDuration(p.duration_seconds) : "vazio"} · {formatWhen(p.updated_at)}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="section">
            <div className="section__header">
              <h2>Enviados recentemente</h2>
              <Link to="/biblioteca">Abrir biblioteca</Link>
            </div>
            {data.recent_media.length === 0 ? (
              <div className="empty">
                <p>Sua biblioteca está vazia.</p>
                <Link to="/biblioteca?enviar=1" className="button">
                  <Upload size={16} aria-hidden="true" /> Enviar arquivos
                </Link>
              </div>
            ) : (
              <ul className="media-grid media-grid--compact">
                {data.recent_media.map((a) => (
                  <li key={a.id}>
                    <Link to={`/biblioteca?arquivo=${a.id}`} className="media-card">
                      <AssetThumb asset={a} />
                      <span className="media-card__title">{a.title}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <details className="section">
            <summary>Estado do servidor</summary>
            <HealthPanel />
          </details>
        </>
      )}
      {creating && <NewProjectDialog onClose={() => setCreating(false)} />}
    </div>
  );
}
