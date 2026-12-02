import { useEffect, useState, type FormEvent } from "react";
import { Loader2, Mic } from "lucide-react";
import { api, ApiError, type Asset, type Job } from "../api";
import { formatWhen } from "../format";
import { useApi } from "../hooks";

type Provider = { name: string; display_name: string; configured: boolean; reason: string; usage_terms: string; characters_this_month: number; account?: string };
type Catalog = { voices: VoiceOption[]; note: string };
type VoiceOption = { id: string; name: string; language: string | null };
type Generation = { id: string; provider: string; voice: string; voice_name: string | null; text: string; created_at: string; job: Job | null; asset: Asset | null };

const MAX = 5000;

export function VoicePage() {
  const providers = useApi((signal) => api<Provider[]>("/voice/providers", { signal }), []);
  const history = useApi(
    (signal) => api<Generation[]>("/voice/generations", { signal }),
    [],
    (list) => list.some((g) => g.job && (g.job.status === "queued" || g.job.status === "running")),
  );
  const [provider, setProvider] = useState("");
  const [voices, setVoices] = useState<VoiceOption[]>([]);
  const [voiceError, setVoiceError] = useState("");
  const [voiceNote, setVoiceNote] = useState("");
  const [loadingVoices, setLoadingVoices] = useState(false);
  const [voice, setVoice] = useState("");
  const [text, setText] = useState("");
  const [rate, setRate] = useState(1);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const configured = (providers.data ?? []).filter((p) => p.configured);
  const current = providers.data?.find((p) => p.name === provider);

  useEffect(() => {
    if (!provider && configured.length) setProvider(configured[0].name);
  }, [provider, configured]);

  useEffect(() => {
    if (!provider) return;
    setVoices([]);
    setVoice("");
    setVoiceError("");
    setVoiceNote("");
    setLoadingVoices(true);
    let stale = false;
    api<Catalog>(`/voice/providers/${provider}/catalog`)
      .then(({ voices: list, note }) => {
        if (stale) return;
        setVoices(list);
        setVoiceNote(note);
        const pt = list.find((v) => v.language?.startsWith("pt")) ?? list[0];
        if (pt) setVoice(pt.id);
      })
      .catch((err) => !stale && setVoiceError(err instanceof ApiError ? err.message : "Não foi possível listar as vozes."))
      .finally(() => !stale && setLoadingVoices(false));
    return () => {
      stale = true;
    };
  }, [provider]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const chosen = voices.find((v) => v.id === voice);
      await api("/voice/generations", { method: "POST", json: { provider, voice_id: voice, voice_name: chosen?.name, text, rate } });
      history.reload();
      providers.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao gerar a voz.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page">
      <header className="page__header">
        <div>
          <h1>Estúdio de Voz</h1>
          <p className="muted">Escreva o texto, escolha a voz e a narração vai para a Biblioteca, pronta para usar no editor.</p>
        </div>
      </header>

      <form className="panel stack" onSubmit={submit}>
        <div className="row">
          <label className="field">
            <span>Provedor</span>
            <select value={provider} onChange={(e) => setProvider(e.target.value)}>
              {(providers.data ?? []).map((p) => (
                <option key={p.name} value={p.name} disabled={!p.configured}>
                  {p.display_name}{p.configured ? "" : " (não configurado)"}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Voz</span>
            <select value={voice} onChange={(e) => setVoice(e.target.value)} disabled={!voices.length}>
              {!voices.length && <option value="">{loadingVoices ? "Carregando vozes…" : "Nenhuma voz disponível"}</option>}
              {voices.map((v) => (
                <option key={v.id} value={v.id}>{v.name}{v.language ? ` · ${v.language}` : ""}</option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Velocidade: {rate.toFixed(2)}×</span>
            <input type="range" min={0.5} max={2} step={0.05} value={rate} onChange={(e) => setRate(Number(e.target.value))} />
          </label>
        </div>
        {current && (
          <p className="small muted">
            {current.account ? `${current.account} ` : ""}
            Gerado aqui pela TriumEdits este mês: {current.characters_this_month.toLocaleString("pt-BR")} caracteres. {current.usage_terms}
          </p>
        )}
        {voiceError && <p role="alert" className="form-error small">{voiceError}</p>}
        {voiceNote && <p className="small bad">{voiceNote}</p>}
        {(providers.data ?? []).filter((p) => !p.configured).map((p) => (
          <p key={p.name} className="small muted">{p.display_name}: {p.reason}</p>
        ))}
        <label className="field">
          <span>Texto ({text.length}/{MAX})</span>
          <textarea className="textarea" rows={6} maxLength={MAX} value={text} onChange={(e) => setText(e.target.value)} placeholder="Ex.: Aproveite a promoção de verão…" />
        </label>
        {error && <p role="alert" className="form-error">{error}</p>}
        <div className="row row--end">
          <button type="submit" className="button button--primary" disabled={busy || !voice || !text.trim()}>
            {busy ? <Loader2 size={16} className="spin" aria-hidden="true" /> : <Mic size={16} aria-hidden="true" />} Gerar narração
          </button>
        </div>
      </form>

      <section className="section">
        <h2>Histórico</h2>
        {(history.data ?? []).length === 0 && <p className="muted">Nenhuma narração ainda.</p>}
        <ul className="voice-history">
          {(history.data ?? []).map((g) => (
            <li key={g.id} className="panel">
              <div className="row row--between">
                <strong>{g.voice_name ?? g.voice}</strong>
                <span className="muted small">{g.provider} · {formatWhen(g.created_at)}</span>
              </div>
              <p className="voice-history__text">{g.text}</p>
              {g.job?.status === "succeeded" && g.asset ? (
                <audio controls preload="none" src={g.asset.content_url} />
              ) : g.job?.status === "failed" ? (
                <p className="bad small">{g.job.error_message}</p>
              ) : (
                <p className="muted small"><Loader2 size={14} className="spin" aria-hidden="true" /> Gerando…</p>
              )}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
