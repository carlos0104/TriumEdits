import { useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { Loader2, Sparkles, Upload } from "lucide-react";
import { api, ApiError, uploadFile, type AspectRatio, type Asset, type AssetPage, type Job } from "../api";
import { AspectBox } from "./AspectBox";
import { Modal } from "./Modal";
import { useApi } from "../hooks";
import { isActive, useJob } from "../jobs";

type Status = { configured: boolean; reason: string; usage_terms: string };
type ArtResult = { project_id: string; notes?: string };
const RATIOS: AspectRatio[] = ["1:1", "9:16", "4:5", "16:9"];
const STAGES: Record<string, string> = {
  style: "Lendo as cores e o estilo da logo…",
  drawing: "Desenhando o fundo…",
  layout: "Montando a arte com a logo e os textos…",
};

/** Picks an image from the library or sends a new one. */
function ImagePicker({ label, hint, images, value, onChange, onUploaded }: {
  label: string; hint: string; images: Asset[]; value: string; onChange: (id: string) => void; onUploaded: (asset: Asset) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");

  async function send(file: File | undefined) {
    if (!file) return;
    setSending(true);
    setError("");
    try {
      const out = await uploadFile(file, null, () => undefined);
      onUploaded(out.asset);
      onChange(out.asset.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Não foi possível enviar a imagem.");
    } finally {
      setSending(false);
      if (input.current) input.current.value = "";
    }
  }

  const chosen = images.find((a) => a.id === value);
  return (
    <div className="field">
      <span>{label}</span>
      <div className="row">
        <select value={value} onChange={(e) => onChange(e.target.value)} aria-label={label}>
          <option value="">Nenhuma</option>
          {images.map((a) => <option key={a.id} value={a.id}>{a.title}</option>)}
        </select>
        <button type="button" className="button" onClick={() => input.current?.click()} disabled={sending}>
          {sending ? <Loader2 size={16} className="spin" aria-hidden="true" /> : <Upload size={16} aria-hidden="true" />} Enviar
        </button>
        <input ref={input} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(e) => void send(e.target.files?.[0])} />
      </div>
      {chosen && <img className="picker-preview" src={chosen.content_url} alt="" />}
      <span className="small muted">{hint}</span>
      {error && <span className="small bad">{error}</span>}
    </div>
  );
}

/** Draws an image with AI (free Cloudflare plan), or a branded art with the real logo on top. */
export function ImageGenerator({ onClose, onCreated }: { onClose: () => void; onCreated: (asset: Asset) => void }) {
  const navigate = useNavigate();
  const status = useApi((signal) => api<Status>("/images/status", { signal }), []);
  const library = useApi((signal) => api<AssetPage>("/media?kind=image&limit=200", { signal }), []);
  const [extra, setExtra] = useState<Asset[]>([]);
  const [mode, setMode] = useState<"image" | "brand">("brand");
  const [prompt, setPrompt] = useState("");
  const [ratio, setRatio] = useState<AspectRatio>("1:1");
  const [logo, setLogo] = useState("");
  const [reference, setReference] = useState("");
  const [headline, setHeadline] = useState("");
  const [subtitle, setSubtitle] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [jobId, setJobId] = useState<string | null>(null);
  const ready = status.data?.configured ?? false;
  const images = [...extra, ...(library.data?.items ?? []).filter((a) => a.kind === "image" && !extra.some((e) => e.id === a.id))];

  const job = useJob<ArtResult>(jobId, (done) => {
    if (done.status === "succeeded" && done.result?.project_id) navigate(`/projetos/${done.result.project_id}/arte`);
    else if (done.status !== "succeeded") setError(done.error_message || "Não foi possível criar a arte.");
    setJobId(null);
  });
  const working = busy || !!jobId;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (mode === "image") {
        const out = await api<{ asset: Asset }>("/images/generate", { method: "POST", json: { prompt, aspect_ratio: ratio } });
        onCreated(out.asset);
        return;
      }
      const started = await api<Job>("/images/brand-art", {
        method: "POST",
        json: { prompt, aspect_ratio: ratio, logo_asset_id: logo || null, reference_asset_id: reference || null, headline, subtitle },
      });
      setJobId(started.id);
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
        <div className="segmented" role="radiogroup" aria-label="O que criar">
          <button type="button" role="radio" aria-checked={mode === "brand"} className={mode === "brand" ? "segmented__on" : ""} onClick={() => setMode("brand")}>
            Arte com a minha marca
          </button>
          <button type="button" role="radio" aria-checked={mode === "image"} className={mode === "image" ? "segmented__on" : ""} onClick={() => setMode("image")}>
            Só a imagem
          </button>
        </div>
        <label className="field">
          <span>{mode === "brand" ? "Tema da arte" : "Descreva a imagem"}</span>
          <textarea className="textarea" rows={3} maxLength={2000} value={prompt} onChange={(e) => setPrompt(e.target.value)}
            placeholder={mode === "brand"
              ? "Ex.: post de lançamento da nova coleção de inverno, clima aconchegante e elegante"
              : "Ex.: mesa de escritório moderna com notebook mostrando gráficos azuis, luz natural, foto realista"} />
        </label>
        {mode === "brand" && (
          <>
            <ImagePicker label="Logo da empresa" images={images} value={logo} onChange={setLogo} onUploaded={(a) => setExtra((l) => [a, ...l])}
              hint="A logo entra na arte do jeito que ela é (a IA não redesenha). Se tiver fundo branco liso, criamos uma cópia sem fundo." />
            <ImagePicker label="Imagem de referência (opcional)" images={images} value={reference} onChange={setReference} onUploaded={(a) => setExtra((l) => [a, ...l])}
              hint="Uma arte de que você gosta: a IA se inspira no clima, nas cores e na composição." />
            <div className="row">
              <label className="field">
                <span>Título na arte (opcional)</span>
                <input maxLength={120} value={headline} onChange={(e) => setHeadline(e.target.value)} placeholder="Ex.: Coleção de inverno" />
              </label>
              <label className="field">
                <span>Texto menor (opcional)</span>
                <input maxLength={200} value={subtitle} onChange={(e) => setSubtitle(e.target.value)} placeholder="Ex.: Chegou na loja e no site" />
              </label>
            </div>
          </>
        )}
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
        <p className="small muted">
          {mode === "brand"
            ? "A arte abre no editor de artes, com fundo, logo e textos em camadas separadas para você ajustar. O Gemini (grátis) lê a logo; o fundo é desenhado pelo FLUX. "
            : "Dica: escreva em inglês para resultados melhores. "}
          {status.data?.usage_terms}
        </p>
        {error && <p role="alert" className="form-error">{error}</p>}
        {jobId && (
          <p className="small muted" role="status">
            {STAGES[job?.stage ?? ""] ?? (isActive(job) || !job ? "Na fila…" : "")} Pode fechar esta janela: a arte vai aparecer em Projetos.
          </p>
        )}
        <div className="row row--end">
          <button type="submit" className="button button--primary" disabled={working || !ready || prompt.trim().length < 3}>
            {working ? <Loader2 size={16} className="spin" aria-hidden="true" /> : <Sparkles size={16} aria-hidden="true" />}
            {mode === "brand" ? " Criar arte" : " Gerar"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
