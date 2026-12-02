import { useState } from "react";
import { Download, Loader2, Save } from "lucide-react";
import { ApiError, uploadFile } from "../api";
import { Modal } from "../components/Modal";
import type { DesignDoc } from "./document";
import { renderDesign, type ExportFormat, type ImageMap } from "./render";

type Props = { title: string; doc: DesignDoc; images: ImageMap; missingImages: number; onClose: () => void };

const MAX_SIDE = 8000;

export function slugify(title: string): string {
  const slug = title
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 60);
  return slug || "arte";
}

export function DesignExportDialog({ title, doc, images, missingImages, onClose }: Props) {
  const [format, setFormat] = useState<ExportFormat>("png");
  const [multiplier, setMultiplier] = useState(1);
  const [busy, setBusy] = useState<"" | "download" | "library">("");
  const [progress, setProgress] = useState(0);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const maxMultiplier = Math.max(1, Math.floor(MAX_SIDE / Math.max(doc.canvas.width, doc.canvas.height)));
  const width = Math.round(doc.canvas.width * multiplier);
  const height = Math.round(doc.canvas.height * multiplier);
  const filename = `${slugify(title)}.${format === "png" ? "png" : "jpg"}`;

  async function render() {
    return renderDesign(doc, images, format, multiplier, 0.92);
  }

  async function download() {
    setBusy("download");
    setError("");
    try {
      const blob = await render();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
      setMessage(`Arquivo ${filename} gerado.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Falha ao gerar a imagem.");
    } finally {
      setBusy("");
    }
  }

  async function saveToLibrary() {
    setBusy("library");
    setError("");
    setProgress(0);
    try {
      const blob = await render();
      const result = await uploadFile(new File([blob], filename, { type: blob.type }), null, setProgress);
      setMessage(result.duplicate ? "Essa imagem igual já estava na Biblioteca." : "Imagem salva na Biblioteca.");
    } catch (err) {
      setError(err instanceof ApiError || err instanceof Error ? err.message : "Falha ao salvar.");
    } finally {
      setBusy("");
    }
  }

  return (
    <Modal title="Exportar arte" onClose={onClose}>
      <div className="stack">
        <fieldset className="quality-picker">
          <legend>Formato</legend>
          <label className={format === "png" ? "ratio ratio--active" : "ratio"}>
            <input type="radio" name="format" checked={format === "png"} onChange={() => setFormat("png")} />
            <span><strong>PNG</strong> <span className="muted small">qualidade máxima, sem perdas</span></span>
          </label>
          <label className={format === "jpeg" ? "ratio ratio--active" : "ratio"}>
            <input type="radio" name="format" checked={format === "jpeg"} onChange={() => setFormat("jpeg")} />
            <span><strong>JPG</strong> <span className="muted small">arquivo menor, ideal para WhatsApp e redes</span></span>
          </label>
        </fieldset>
        <label className="field">
          <span>Tamanho</span>
          <select value={multiplier} onChange={(e) => setMultiplier(Number(e.target.value))}>
            {[1, 2, 3].filter((m) => m <= maxMultiplier).map((m) => (
              <option key={m} value={m}>
                {m === 1 ? "Original" : `${m}× maior`} ({Math.round(doc.canvas.width * m)}×{Math.round(doc.canvas.height * m)} px)
              </option>
            ))}
          </select>
        </label>
        <p className="muted small">{width}×{height} px · {filename}</p>
        {missingImages > 0 && (
          <p className="form-error small">{missingImages} imagem(ns) ainda carregando ou removida(s) da Biblioteca; elas sairão como um bloco cinza.</p>
        )}
        {busy === "library" && <progress max={1} value={progress} aria-label="Enviando" />}
        {message && <p className="ok small" role="status">{message}</p>}
        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="row row--end">
          <button type="button" className="button" onClick={() => void saveToLibrary()} disabled={!!busy}>
            {busy === "library" ? <Loader2 size={16} className="spin" aria-hidden="true" /> : <Save size={16} aria-hidden="true" />} Salvar na Biblioteca
          </button>
          <button type="button" className="button button--primary" onClick={() => void download()} disabled={!!busy}>
            {busy === "download" ? <Loader2 size={16} className="spin" aria-hidden="true" /> : <Download size={16} aria-hidden="true" />} Baixar
          </button>
        </div>
      </div>
    </Modal>
  );
}
