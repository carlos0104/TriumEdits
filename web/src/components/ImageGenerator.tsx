import { useState, type FormEvent } from "react";
import { Loader2, Sparkles } from "lucide-react";
import { api, ApiError, type AspectRatio, type Asset } from "../api";
import { AspectBox } from "./AspectBox";
import { Modal } from "./Modal";
import { useApi } from "../hooks";

type Status = { configured: boolean; reason: string; usage_terms: string };
const RATIOS: AspectRatio[] = ["1:1", "9:16", "4:5", "16:9"];

/** Draws an image with AI (free Cloudflare plan) and saves it in the library. */
export function ImageGenerator({ onClose, onCreated }: { onClose: () => void; onCreated: (asset: Asset) => void }) {
  const status = useApi((signal) => api<Status>("/images/status", { signal }), []);
  const [prompt, setPrompt] = useState("");
  const [ratio, setRatio] = useState<AspectRatio>("1:1");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const ready = status.data?.configured ?? false;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const out = await api<{ asset: Asset }>("/images/generate", { method: "POST", json: { prompt, aspect_ratio: ratio } });
      onCreated(out.asset);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Não foi possível gerar a imagem.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Gerar imagem com IA" onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        {status.data && !ready && <p className="small bad">{status.data.reason}</p>}
        <label className="field">
          <span>Descreva a imagem</span>
          <textarea className="textarea" rows={3} maxLength={2000} value={prompt} onChange={(e) => setPrompt(e.target.value)}
            placeholder="Ex.: mesa de escritório moderna com notebook mostrando gráficos azuis, luz natural, foto realista" />
        </label>
        <fieldset className="ratio-picker">
          <legend>Formato</legend>
          {RATIOS.map((r) => (
            <label key={r} className={r === ratio ? "ratio ratio--active" : "ratio"}>
              <input type="radio" name="image-ratio" value={r} checked={r === ratio} onChange={() => setRatio(r)} />
              <AspectBox ratio={r} size={28} />
              <span>{r}</span>
            </label>
          ))}
        </fieldset>
        <p className="small muted">Dica: escreva em inglês para resultados melhores. {status.data?.usage_terms}</p>
        {error && <p role="alert" className="form-error">{error}</p>}
        <div className="row row--end">
          <button type="submit" className="button button--primary" disabled={busy || !ready || prompt.trim().length < 3}>
            {busy ? <Loader2 size={16} className="spin" aria-hidden="true" /> : <Sparkles size={16} aria-hidden="true" />} Gerar
          </button>
        </div>
      </form>
    </Modal>
  );
}
