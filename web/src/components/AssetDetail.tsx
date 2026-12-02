import { useEffect, useState, type FormEvent } from "react";
import { Download, RefreshCw, Trash2 } from "lucide-react";
import { api, ApiError, type Asset, type Folder } from "../api";
import { formatBytes, formatDuration, formatWhen, KIND_LABELS } from "../format";
import { useApi } from "../hooks";
import { Modal } from "./Modal";

type Props = { id: string; folders: Folder[]; onClose: () => void; onChanged: () => void };

export function AssetDetail({ id, folders, onClose, onChanged }: Props) {
  const { data: asset, error: loadError, reload } = useApi(
    (signal) => api<Asset>(`/media/${id}`, { signal }),
    [id],
    (a) => a.status === "processing",
  );
  const [title, setTitle] = useState("");
  const [tags, setTags] = useState("");
  const [folderId, setFolderId] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [usedBy, setUsedBy] = useState<string[]>([]);
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => {
    if (!asset) return;
    setTitle(asset.title);
    setTags(asset.tags.join(", "));
    setFolderId(asset.folder_id ?? "");
  }, [asset]);

  if (loadError) {
    return (
      <Modal title="Arquivo" onClose={onClose}>
        <p role="alert" className="form-error">{loadError}</p>
      </Modal>
    );
  }
  if (!asset) return null;

  async function save(event: FormEvent) {
    event.preventDefault();
    setError("");
    setMessage("");
    try {
      await api(`/media/${id}`, {
        method: "PATCH",
        json: {
          title,
          folder_id: folderId || null,
          tags: tags.split(",").map((t) => t.trim()).filter(Boolean),
        },
      });
      setMessage("Alterações salvas.");
      reload();
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao salvar.");
    }
  }

  async function remove() {
    setError("");
    try {
      await api(`/media/${id}`, { method: "DELETE" });
      onChanged();
      onClose();
    } catch (err) {
      setConfirmDelete(false);
      if (err instanceof ApiError && err.status === 409) {
        setUsedBy(((err.detail as { projects?: string[] })?.projects) ?? []);
      }
      setError(err instanceof ApiError ? err.message : "Falha ao remover.");
    }
  }

  async function reprocess() {
    try {
      await api(`/media/${id}/reprocess`, { method: "POST" });
      reload();
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao reprocessar.");
    }
  }

  const facts = [
    KIND_LABELS[asset.kind],
    asset.width && asset.height ? `${asset.width}×${asset.height}` : null,
    asset.fps ? `${Math.round(asset.fps * 100) / 100} fps` : null,
    asset.duration_seconds != null && asset.kind !== "image" ? formatDuration(asset.duration_seconds) : null,
    asset.kind === "video" && asset.has_audio === false ? "sem áudio" : null,
    formatBytes(asset.size_bytes),
  ].filter(Boolean);

  return (
    <Modal title={asset.title} onClose={onClose} wide>
      <div className="detail">
        <div className="detail__preview">
          {asset.status === "processing" && <p className="muted">Processando o arquivo…</p>}
          {asset.status === "failed" && (
            <div className="stack">
              <p className="bad">{asset.error_message}</p>
              <button type="button" className="button" onClick={() => void reprocess()}>
                <RefreshCw size={16} aria-hidden="true" /> Tentar de novo
              </button>
            </div>
          )}
          {asset.status === "ready" && asset.kind === "video" && (
            <video src={asset.content_url} controls preload="metadata" poster={asset.thumbnail_url ?? undefined} />
          )}
          {asset.status === "ready" && asset.kind === "image" && <img src={asset.content_url} alt={asset.title} />}
          {asset.status === "ready" && asset.kind === "audio" && <audio src={asset.content_url} controls preload="metadata" />}
        </div>
        <div className="detail__info">
          <p className="muted small">{facts.join(" · ")}</p>
          <p className="muted small">
            {asset.original_filename} · enviado {formatWhen(asset.created_at)}
          </p>
          <form className="stack" onSubmit={save}>
            <label className="field">
              <span>Nome</span>
              <input required maxLength={255} value={title} onChange={(e) => setTitle(e.target.value)} />
            </label>
            <label className="field">
              <span>Pasta</span>
              <select value={folderId} onChange={(e) => setFolderId(e.target.value)}>
                <option value="">Sem pasta</option>
                {folders.map((f) => (
                  <option key={f.id} value={f.id}>{f.name}</option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>Tags (separadas por vírgula)</span>
              <input value={tags} onChange={(e) => setTags(e.target.value)} placeholder="cliente, intro" />
            </label>
            {message && <p className="ok small" role="status">{message}</p>}
            {error && (
              <div role="alert" className="form-error">
                {error}
                {usedBy.length > 0 && <ul>{usedBy.map((p) => <li key={p}>{p}</li>)}</ul>}
              </div>
            )}
            <div className="row row--between">
              <div className="row">
                <a className="button" href={asset.content_url} download={asset.original_filename ?? undefined}>
                  <Download size={16} aria-hidden="true" /> Baixar original
                </a>
                <button type="button" className="button button--danger" onClick={() => setConfirmDelete(true)}>
                  <Trash2 size={16} aria-hidden="true" /> Remover
                </button>
              </div>
              <button type="submit" className="button button--primary">Salvar</button>
            </div>
          </form>
          {confirmDelete && (
            <div className="confirm" role="alertdialog" aria-label="Confirmar remoção">
              <p>Remover “{asset.title}” da biblioteca? O original continua guardado no servidor.</p>
              <div className="row row--end">
                <button type="button" className="button" onClick={() => setConfirmDelete(false)}>Cancelar</button>
                <button type="button" className="button button--danger" onClick={() => void remove()}>Remover</button>
              </div>
            </div>
          )}
        </div>
      </div>
    </Modal>
  );
}
