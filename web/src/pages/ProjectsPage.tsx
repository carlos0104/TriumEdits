import { useState } from "react";
import { Link } from "react-router";
import { Plus, Search } from "lucide-react";
import { api, type ProjectPage } from "../api";
import { AspectBox } from "../components/AspectBox";
import { NewProjectDialog } from "../components/NewProjectDialog";
import { formatDuration, formatWhen } from "../format";
import { useApi } from "../hooks";

export function ProjectsPage() {
  const [q, setQ] = useState("");
  const [creating, setCreating] = useState(false);
  const { data, error } = useApi(
    (signal) => api<ProjectPage>(`/projects?limit=100&q=${encodeURIComponent(q)}`, { signal }),
    [q],
  );

  return (
    <div className="page">
      <header className="page__header">
        <h1>Projetos</h1>
        <button type="button" className="button button--primary" onClick={() => setCreating(true)}>
          <Plus size={16} aria-hidden="true" /> Novo projeto
        </button>
      </header>
      <label className="search">
        <Search size={16} aria-hidden="true" />
        <input type="search" placeholder="Buscar projetos" aria-label="Buscar projetos" value={q} onChange={(e) => setQ(e.target.value)} />
      </label>
      {error && <p role="alert" className="form-error">{error}</p>}
      {data && data.items.length === 0 && (
        <div className="empty">
          <p>{q ? "Nenhum projeto encontrado." : "Você ainda não tem projetos."}</p>
        </div>
      )}
      {data && data.items.length > 0 && (
        <ul className="project-grid">
          {data.items.map((p) => (
            <li key={p.id}>
              <Link to={`/projetos/${p.id}`} className="project-card">
                <AspectBox ratio={p.aspect_ratio} />
                <span className="project-card__title">{p.title}</span>
                <span className="muted small">
                  {p.aspect_ratio} · {p.duration_seconds ? formatDuration(p.duration_seconds) : "vazio"} · versão {p.revision}
                </span>
                <span className="muted small">Editado {formatWhen(p.updated_at)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {creating && <NewProjectDialog onClose={() => setCreating(false)} />}
    </div>
  );
}
