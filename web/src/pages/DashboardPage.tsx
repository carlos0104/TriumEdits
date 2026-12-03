import { useState } from "react";
import { Link } from "react-router";
import { FolderKanban, HardDrive, Images, Loader2, Mic, Plus, RefreshCw, Sparkles, Upload, Wand2 } from "lucide-react";
import { api, type Dashboard } from "../api";
import { JOB_LABELS } from "../jobs";
import { useAuth } from "../auth";
import { AspectBox } from "../components/AspectBox";
import { AssetThumb } from "../components/AssetThumb";
import { NewProjectDialog } from "../components/NewProjectDialog";
import { formatBytes, formatWhen, projectMeta } from "../format";
import { useApi } from "../hooks";
import { HealthPanel } from "../HealthPanel";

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
      </header>

      <nav className="quick-actions" aria-label="Atalhos">
        <Link to="/criar?modo=ia" className="quick-action quick-action--main">
          <span className="quick-action__icon"><Wand2 size={20} aria-hidden="true" /></span>
          <span className="quick-action__title">Criar com IA</span>
          <span className="quick-action__text">Descreva e a IA monta o vídeo</span>
        </Link>
        <Link to="/criar?modo=recriar" className="quick-action">
          <span className="quick-action__icon"><RefreshCw size={20} aria-hidden="true" /></span>
          <span className="quick-action__title">Recriar vídeo</span>
          <span className="quick-action__text">Uma versão nova de um vídeo pronto</span>
        </Link>
        <button type="button" className="quick-action" onClick={() => setCreating(true)}>
          <span className="quick-action__icon"><Plus size={20} aria-hidden="true" /></span>
          <span className="quick-action__title">Novo projeto</span>
          <span className="quick-action__text">Vídeo ou arte em branco</span>
        </button>
        <Link to="/biblioteca?enviar=1" className="quick-action">
          <span className="quick-action__icon"><Upload size={20} aria-hidden="true" /></span>
          <span className="quick-action__title">Enviar arquivos</span>
          <span className="quick-action__text">Fotos, vídeos e músicas</span>
        </Link>
        <Link to="/reels" className="quick-action">
          <span className="quick-action__icon"><Sparkles size={20} aria-hidden="true" /></span>
          <span className="quick-action__title">Reels automáticos</span>
          <span className="quick-action__text">Cortes de um vídeo longo</span>
        </Link>
        <Link to="/voz" className="quick-action">
          <span className="quick-action__icon"><Mic size={20} aria-hidden="true" /></span>
          <span className="quick-action__title">Narração</span>
          <span className="quick-action__text">Texto em voz natural</span>
        </Link>
      </nav>

      {error && <p role="alert" className="form-error">{error}</p>}
      {!data && !error && <p className="muted">Carregando…</p>}

      {data && (
        <>
          <p className="summary muted" aria-label="Resumo">
            <span><FolderKanban size={15} aria-hidden="true" /> <strong>{data.totals.projects}</strong> {data.totals.projects === 1 ? "projeto" : "projetos"}</span>
            <span><Images size={15} aria-hidden="true" /> <strong>{data.totals.media}</strong> {data.totals.media === 1 ? "arquivo" : "arquivos"}</span>
            <span><HardDrive size={15} aria-hidden="true" /> <strong>{formatBytes(data.totals.storage_bytes)}</strong> armazenados</span>
          </p>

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
                      <span className="project-card__body">
                        <span className="project-card__title">{p.title}</span>
                        <span className="muted small">
                          {projectMeta(p)} · {formatWhen(p.updated_at)}
                        </span>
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
