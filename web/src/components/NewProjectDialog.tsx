import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { Clapperboard, Palette } from "lucide-react";
import { api, ApiError, editorPath, type AspectRatio, type DesignPreset, type Project } from "../api";
import { ASPECT_LABELS } from "../format";
import { useApi } from "../hooks";
import { AspectBox } from "./AspectBox";
import { Modal } from "./Modal";

const RATIOS: AspectRatio[] = ["9:16", "1:1", "4:5", "16:9"];

type Kind = "video" | "design";

export function NewProjectDialog({ onClose, initialKind = "video" }: { onClose: () => void; initialKind?: Kind }) {
  const navigate = useNavigate();
  const presets = useApi((signal) => api<DesignPreset[]>("/design-presets", { signal }), []);
  const [kind, setKind] = useState<Kind>(initialKind);
  const [title, setTitle] = useState("");
  const [ratio, setRatio] = useState<AspectRatio>("9:16");
  const [preset, setPreset] = useState("post");
  const [width, setWidth] = useState(1200);
  const [height, setHeight] = useState(628);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      const json =
        kind === "video"
          ? { title, aspect_ratio: ratio }
          : preset === "custom"
            ? { title, kind, width, height }
            : { title, kind, preset };
      const project = await api<Project>("/projects", { method: "POST", json });
      navigate(editorPath(project));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Não foi possível criar o projeto.");
      setBusy(false);
    }
  }

  const sizeOk = kind === "video" || preset !== "custom" || (width >= 16 && width <= 8000 && height >= 16 && height <= 8000);

  return (
    <Modal title="Novo projeto" onClose={onClose}>
      <form onSubmit={submit} className="stack">
        <div className="segmented" role="radiogroup" aria-label="Tipo de projeto">
          <button type="button" role="radio" aria-checked={kind === "video"} className={kind === "video" ? "segmented__on" : ""} onClick={() => setKind("video")}>
            <Clapperboard size={16} aria-hidden="true" /> Vídeo
          </button>
          <button type="button" role="radio" aria-checked={kind === "design"} className={kind === "design" ? "segmented__on" : ""} onClick={() => setKind("design")}>
            <Palette size={16} aria-hidden="true" /> Arte (post, story, capa)
          </button>
        </div>
        <label className="field">
          <span>Nome</span>
          <input required maxLength={255} value={title} onChange={(e) => setTitle(e.target.value)} placeholder={kind === "video" ? "Ex.: Reels da promoção" : "Ex.: Post de inauguração"} />
        </label>
        {kind === "video" ? (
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
        ) : (
          <fieldset className="ratio-picker">
            <legend>Formato</legend>
            {(presets.data ?? []).map((p) => (
              <label key={p.id} className={p.id === preset ? "ratio ratio--active" : "ratio"}>
                <input type="radio" name="preset" value={p.id} checked={p.id === preset} onChange={() => setPreset(p.id)} />
                <AspectBox ratio={`${p.width}:${p.height}`} size={40} />
                <span>{p.label} <span className="muted small">{p.width}×{p.height}</span></span>
              </label>
            ))}
            <label className={preset === "custom" ? "ratio ratio--active" : "ratio"}>
              <input type="radio" name="preset" value="custom" checked={preset === "custom"} onChange={() => setPreset("custom")} />
              <AspectBox ratio={`${width}:${height}`} size={40} />
              <span>Tamanho personalizado</span>
            </label>
            {preset === "custom" && (
              <div className="row">
                <label className="field">
                  <span>Largura (px)</span>
                  <input type="number" min={16} max={8000} value={width} onChange={(e) => setWidth(Number(e.target.value))} />
                </label>
                <label className="field">
                  <span>Altura (px)</span>
                  <input type="number" min={16} max={8000} value={height} onChange={(e) => setHeight(Number(e.target.value))} />
                </label>
              </div>
            )}
          </fieldset>
        )}
        {error && <p role="alert" className="form-error">{error}</p>}
        <div className="row row--end">
          <button type="button" className="button" onClick={onClose}>Cancelar</button>
          <button type="submit" className="button button--primary" disabled={busy || !title.trim() || !sizeOk}>Criar projeto</button>
        </div>
      </form>
    </Modal>
  );
}
