import { useState } from "react";
import { Captions, Loader2, ScissorsLineDashed } from "lucide-react";
import { ApiError, runUntilReady, type AnalysisState, type TranscriptState } from "../api";
import { addCaptions, removeSilences, type Doc, type MediaClip } from "./document";

type Props = { doc: Doc; clip: MediaClip; onChange: (doc: Doc) => void };

export function AutoTools({ doc, clip, onChange }: Props) {
  const [busy, setBusy] = useState<"" | "silence" | "captions">("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function silences() {
    setBusy("silence");
    setError("");
    setMessage("Analisando o áudio…");
    try {
      const state = await runUntilReady<AnalysisState>(`/media/${clip.asset_id}/analysis`, undefined);
      if (state.status !== "ready" || !state.analysis) throw new Error(state.job?.error_message ?? "A análise falhou.");
      const result = removeSilences(doc, clip.id, state.analysis.silences);
      if (!result) setMessage("Nenhum silêncio longo encontrado neste trecho.");
      else {
        onChange(result.doc);
        setMessage(`${result.removed.toFixed(1)} s de silêncio removidos. Use Desfazer se quiser voltar.`);
      }
    } catch (err) {
      setMessage("");
      setError(err instanceof ApiError || err instanceof Error ? err.message : "Falha na análise.");
    } finally {
      setBusy("");
    }
  }

  async function captions() {
    setBusy("captions");
    setError("");
    setMessage("Transcrevendo a fala… (a primeira vez pode demorar alguns minutos)");
    try {
      const state = await runUntilReady<TranscriptState>(`/media/${clip.asset_id}/transcript`, { language: "pt" });
      if (state.status !== "ready" || !state.transcript) throw new Error(state.job?.error_message ?? "A transcrição falhou.");
      const result = addCaptions(doc, clip.id, state.transcript.words);
      if (!result) setMessage("Nenhuma fala encontrada neste trecho.");
      else {
        onChange(result.doc);
        setMessage(`${result.count} legendas criadas na faixa Legendas.`);
      }
    } catch (err) {
      setMessage("");
      setError(err instanceof ApiError || err instanceof Error ? err.message : "Falha na transcrição.");
    } finally {
      setBusy("");
    }
  }

  return (
    <fieldset className="inspector__group">
      <legend>Automático</legend>
      <button type="button" className="button" onClick={() => void silences()} disabled={!!busy}>
        {busy === "silence" ? <Loader2 size={16} className="spin" aria-hidden="true" /> : <ScissorsLineDashed size={16} aria-hidden="true" />} Remover silêncios
      </button>
      <button type="button" className="button" onClick={() => void captions()} disabled={!!busy}>
        {busy === "captions" ? <Loader2 size={16} className="spin" aria-hidden="true" /> : <Captions size={16} aria-hidden="true" />} Gerar legendas
      </button>
      {message && <p className="small muted" role="status">{message}</p>}
      {error && <p className="small form-error" role="alert">{error}</p>}
    </fieldset>
  );
}
