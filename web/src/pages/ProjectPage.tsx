import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { ArrowLeft, Clapperboard, Palette, Pencil, Trash2 } from "lucide-react";
import { api, ApiError, editorPath, isDesignDocument, type Project, type Revision } from "../api";
import { AspectBox } from "../components/AspectBox";
import { Modal } from "../components/Modal";
import { formatDuration, formatWhen } from "../format";
import { useApi } from "../hooks";

const TRACK_LABELS: Record<string, string> = {
  video: "Vídeo",
  overlay: "Sobreposição",
  audio: "Áudio",
  text: "Texto",
  captions: "Legendas",
};

export function ProjectPage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const project = useApi((signal) => api<Project>(`/projects/${id}`, { signal }), [id]);
  const revisions = useApi((signal) => api<Revision[]>(`/projects/${id}/revisions`, { signal }), [id]);
  const [renaming, setRenaming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [title, setTitle] = useState("");
  const [error, setError] = useState("");

  if (project.error) {
    return (
      <div className="page">
        <p role="alert" className="form-error">{project.error}</p>
        <Link to="/projetos">Voltar aos projetos</Link>
      </div>
    );
  }
  const p = project.data;
  if (!p) return <div className="page"><p className="muted">Carregando…</p></div>;

  async function rename(event: FormEvent) {
    event.preventDefault();
    try {
      await api(`/projects/${id}`, { method: "PATCH", json: { title } });
      setRenaming(false);
      project.reload();
      revisions.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao renomear.");
    }
  }

  async function remove() {
    try {
      await api(`/projects/${id}`, { method: "DELETE" });
      navigate("/projetos");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao excluir.");
    }
  }

  return (
    <div className="page">
      <Link to="/projetos" className="back"><ArrowLeft size={16} aria-hidden="true" /> Projetos</Link>
      <header className="page__header">
        <div className="row">
          <AspectBox ratio={p.aspect_ratio} size={48} />
          <div>
            <h1>{p.title}</h1>
            <p className="muted">
              {isDesignDocument(p.document)
                ? `Arte · ${p.document.canvas.width}×${p.document.canvas.height} px · ${p.document.layers.length} camada(s)`
                : `${p.document.canvas.width}×${p.document.canvas.height} · ${p.document.canvas.fps} fps · ${p.duration_seconds ? formatDuration(p.duration_seconds) : "sem conteúdo ainda"}`}{" "}
              · versão {p.revision}
            </p>
          </div>
        </div>
        <div className="row">
          <Link to={editorPath(p)} className="button button--primary">
            {p.kind === "design" ? <Palette size={16} aria-hidden="true" /> : <Clapperboard size={16} aria-hidden="true" />} Abrir no editor
          </Link>
          <button type="button" className="button" onClick={() => { setTitle(p.title); setRenaming(true); }}>
            <Pencil size={16} aria-hidden="true" /> Renomear
          </button>
          <button type="button" className="button button--danger" onClick={() => setDeleting(true)}>
            <Trash2 size={16} aria-hidden="true" /> Excluir
          </button>
        </div>
      </header>
      {error && <p role="alert" className="form-error">{error}</p>}

      {!isDesignDocument(p.document) && (
      <section className="panel">
        <h2>Linha do tempo</h2>
        <ul className="tracks">
          {p.document.tracks.map((t) => (
            <li key={t.id}>
              <span>{t.name || TRACK_LABELS[t.kind] || t.kind}</span>
              <span className="muted small">{t.clips.length} {t.clips.length === 1 ? "item" : "itens"}</span>
            </li>
          ))}
        </ul>
      </section>
      )}

      <section className="panel">
        <h2>Histórico de versões</h2>
        <ol className="revisions">
          {(revisions.data ?? []).map((r) => (
            <li key={r.number}>
              <strong>Versão {r.number}</strong>
              <span>{r.message ?? "Alterações salvas"}</span>
              <span className="muted small">{formatWhen(r.created_at)}</span>
            </li>
          ))}
        </ol>
      </section>

      {renaming && (
        <Modal title="Renomear projeto" onClose={() => setRenaming(false)}>
          <form onSubmit={rename} className="stack">
            <label className="field">
              <span>Nome</span>
              <input required maxLength={255} value={title} onChange={(e) => setTitle(e.target.value)} />
            </label>
            <div className="row row--end">
              <button type="button" className="button" onClick={() => setRenaming(false)}>Cancelar</button>
              <button type="submit" className="button button--primary" disabled={!title.trim()}>Salvar</button>
            </div>
          </form>
        </Modal>
      )}
      {deleting && (
        <Modal title="Excluir projeto?" onClose={() => setDeleting(false)}>
          <p>
            “{p.title}” sai da sua lista. As versões ficam guardadas no banco e os arquivos da biblioteca não são apagados.
          </p>
          <div className="row row--end">
            <button type="button" className="button" onClick={() => setDeleting(false)}>Cancelar</button>
            <button type="button" className="button button--danger" onClick={() => void remove()}>Excluir</button>
          </div>
        </Modal>
      )}
    </div>
  );
}
