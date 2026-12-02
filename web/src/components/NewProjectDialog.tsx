import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { api, ApiError, type AspectRatio, type Project } from "../api";
import { ASPECT_LABELS } from "../format";
import { AspectBox } from "./AspectBox";
import { Modal } from "./Modal";

const RATIOS: AspectRatio[] = ["9:16", "1:1", "4:5", "16:9"];

export function NewProjectDialog({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const [title, setTitle] = useState("");
  const [ratio, setRatio] = useState<AspectRatio>("9:16");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      const project = await api<Project>("/projects", { method: "POST", json: { title, aspect_ratio: ratio } });
      navigate(`/projetos/${project.id}/editar`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Não foi possível criar o projeto.");
      setBusy(false);
    }
  }

  return (
    <Modal title="Novo projeto de vídeo" onClose={onClose}>
      <form onSubmit={submit} className="stack">
        <label className="field">
          <span>Nome</span>
          <input required maxLength={255} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Ex.: Reels da promoção" />
        </label>
        <fieldset className="ratio-picker">
          <legend>Formato</legend>
          {RATIOS.map((r) => (
            <label key={r} className={r === ratio ? "ratio ratio--active" : "ratio"}>
              <input type="radio" name="ratio" value={r} checked={r === ratio} onChange={() => setRatio(r)} />
              <AspectBox ratio={r} size={40} />
              <span>{ASPECT_LABELS[r]}</span>
            </label>
          ))}
        </fieldset>
        {error && <p role="alert" className="form-error">{error}</p>}
        <div className="row row--end">
          <button type="button" className="button" onClick={onClose}>Cancelar</button>
          <button type="submit" className="button button--primary" disabled={busy || !title.trim()}>Criar projeto</button>
        </div>
      </form>
    </Modal>
  );
}
