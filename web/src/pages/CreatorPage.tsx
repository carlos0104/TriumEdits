import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { ArrowDown, ArrowUp, Loader2, PenLine, Plus, RefreshCw, Sparkles, Trash2, Wand2 } from "lucide-react";
import { api, ApiError, type AspectRatio, type AssetPage, type Job } from "../api";
import { AspectBox } from "../components/AspectBox";
import { AssetThumb } from "../components/AssetThumb";
import { ASPECT_LABELS, formatDuration } from "../format";
import { useApi } from "../hooks";
import { isActive, loadDraft, saveDraft, useJob } from "../jobs";

type Status = { llm_configured: boolean; llm_reason: string; llm_provider: string | null; usage_terms: string };
type Scene = { narration: string; headline: string; keywords: string[]; seconds: number; asset_id: string | null; source_in?: number | null };
type Material = { id: string; kind: string; title: string; tags: string[]; duration: number | null };
type Plan = { title: string; aspect_ratio: AspectRatio; source: "ai" | "script"; scenes: Scene[]; materials: Material[]; notes?: string };
type VoiceProvider = { name: string; display_name: string; configured: boolean };
type VoiceOption = { id: string; name: string; language: string | null };
type BuildResult = { project_id: string; duration_seconds: number; scenes: number; warnings?: string[] };

const RATIOS: AspectRatio[] = ["9:16", "1:1", "4:5", "16:9"];

type Mode = "ai" | "script" | "remake";
type Draft = {
  mode: Mode; remakeId: string; wishes: string; prompt: string; script: string; ratio: AspectRatio; seconds: number;
  plan: Plan | null; planJobId: string | null; buildJobId: string | null;
  voiceProvider: string; voice: string; captions: boolean; music: string;
};
const DRAFT_KEY = "trium-creator-draft";
const MODES = [
  { id: "ai" as const, title: "A IA escreve", text: "Você descreve, a IA faz o roteiro", icon: Sparkles },
  { id: "script" as const, title: "Eu escrevo", text: "Cole seu roteiro pronto", icon: PenLine },
  { id: "remake" as const, title: "Recriar um vídeo", text: "Nova versão de um vídeo pronto", icon: RefreshCw },
];

export function CreatorPage() {
  const status = useApi((signal) => api<Status>("/creator/status", { signal }), []);
  const library = useApi((signal) => api<AssetPage>("/media?limit=200", { signal }), []);
  const voiceProviders = useApi((signal) => api<VoiceProvider[]>("/voice/providers", { signal }), []);

  // Everything typed here is kept in this browser, so leaving the page and coming back loses nothing.
  const [saved] = useState(() => loadDraft<Draft>(DRAFT_KEY));
  // A shortcut from the home page (?modo=ia|roteiro|recriar) picks the mode.
  const [params] = useSearchParams();
  const asked = ({ ia: "ai", roteiro: "script", recriar: "remake" } as Record<string, Mode>)[params.get("modo") ?? ""];
  const [mode, setMode] = useState<Mode>(asked ?? saved.mode ?? "ai");
  const [remakeId, setRemakeId] = useState(saved.remakeId ?? "");
  const [wishes, setWishes] = useState(saved.wishes ?? "");
  const [prompt, setPrompt] = useState(saved.prompt ?? "");
  const [script, setScript] = useState(saved.script ?? "");
  const [ratio, setRatio] = useState<AspectRatio>(saved.ratio ?? "9:16");
  const [seconds, setSeconds] = useState(saved.seconds ?? 30);
  const [plan, setPlan] = useState<Plan | null>(saved.plan ?? null);
  const [planJobId, setPlanJobId] = useState<string | null>(saved.planJobId ?? null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");

  const [voiceProvider, setVoiceProvider] = useState(saved.voiceProvider ?? "");
  const [voices, setVoices] = useState<VoiceOption[]>([]);
  const [voiceNote, setVoiceNote] = useState("");
  const [voice, setVoice] = useState(saved.voice ?? "");
  const [captions, setCaptions] = useState(saved.captions ?? true);
  const [music, setMusic] = useState(saved.music ?? "");
  const [buildJobId, setBuildJobId] = useState<string | null>(saved.buildJobId ?? null);

  useEffect(() => {
    saveDraft(DRAFT_KEY, { mode, remakeId, wishes, prompt, script, ratio, seconds, plan, planJobId, buildJobId, voiceProvider, voice, captions, music });
  }, [mode, remakeId, wishes, prompt, script, ratio, seconds, plan, planJobId, buildJobId, voiceProvider, voice, captions, music]);

  // The script is written by the server in the background; this only follows it.
  const planJob = useJob<{ plan: Plan }>(planJobId, (done) => {
    if (done.status === "succeeded" && done.result?.plan) {
      setPlan(done.result.plan);
      setBuildJobId(null);
    } else if (done.status !== "succeeded") {
      setError(done.error_message || "Não foi possível preparar o roteiro.");
    }
    setPlanJobId(null);
  });
  const job = useJob<BuildResult>(buildJobId);

  const llmReady = status.data?.llm_configured ?? false;
  useEffect(() => {
    if (status.data && !status.data.llm_configured && mode !== "script") setMode("script");
  }, [status.data, mode]);

  useEffect(() => {
    setVoices([]);
    setVoiceNote("");
    if (!voiceProvider) return;
    let stale = false;
    api<{ voices: VoiceOption[]; note: string }>(`/voice/providers/${voiceProvider}/catalog`)
      .then(({ voices: list, note }) => {
        if (stale) return;
        setVoices(list);
        setVoiceNote(note);
        setVoice((current) => (list.some((v) => v.id === current) ? current : ((list.find((v) => v.language?.startsWith("pt")) ?? list[0])?.id ?? "")));
      })
      .catch((err) => {
        if (stale) return;
        setVoices([]);
        setVoiceNote(err instanceof ApiError ? err.message : "Não foi possível listar as vozes.");
      });
    return () => {
      stale = true;
    };
  }, [voiceProvider]);

  const audio = (library.data?.items ?? []).filter((a) => a.kind === "audio" && a.status === "ready");
  const videos = (library.data?.items ?? []).filter((a) => a.kind === "video" && a.status === "ready");
  const thumbs = new Map((library.data?.items ?? []).map((a) => [a.id, a]));
  const planning = starting || !!planJobId;

  async function makePlan(event: FormEvent) {
    event.preventDefault();
    setStarting(true);
    setError("");
    setBuildJobId(null);
    try {
      if (mode === "remake") {
        const started = await api<Job>("/creator/remake/start", { method: "POST", json: { asset_id: remakeId, wishes, seconds, aspect_ratio: ratio } });
        setPlanJobId(started.id);
        return;
      }
      const body = mode === "script" ? { prompt, script, seconds, aspect_ratio: ratio } : { prompt, seconds, aspect_ratio: ratio };
      const started = await api<Job>("/creator/plan/start", { method: "POST", json: body });
      setPlanJobId(started.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Não foi possível preparar o roteiro.");
    } finally {
      setStarting(false);
    }
  }

  function startOver() {
    setPlan(null);
    setPlanJobId(null);
    setBuildJobId(null);
    setError("");
  }

  function setScene(index: number, patch: Partial<Scene>) {
    if (!plan) return;
    setPlan({ ...plan, scenes: plan.scenes.map((s, i) => (i === index ? { ...s, ...patch } : s)) });
  }

  function moveScene(index: number, delta: number) {
    if (!plan) return;
    const scenes = [...plan.scenes];
    const [scene] = scenes.splice(index, 1);
    scenes.splice(Math.max(0, Math.min(scenes.length, index + delta)), 0, scene);
    setPlan({ ...plan, scenes });
  }

  async function build() {
    if (!plan) return;
    setError("");
    try {
      const chosen = voices.find((v) => v.id === voice);
      const started = await api<Job>("/creator/build", {
        method: "POST",
        json: {
          title: plan.title,
          aspect_ratio: plan.aspect_ratio,
          source: plan.source,
          scenes: plan.scenes.filter((s) => s.narration.trim() || s.headline.trim()),
          voice: voiceProvider && voice ? { provider: voiceProvider, voice_id: voice, voice_name: chosen?.name } : null,
          captions,
          music_asset_id: music || null,
        },
      });
      setBuildJobId(started.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao montar o vídeo.");
    }
  }

  const building = isActive(job) || (!!buildJobId && !job);
  const result = job?.status === "succeeded" ? job.result ?? null : null;
  const estimated = plan ? plan.scenes.reduce((sum, s) => sum + (s.seconds || 0), 0) : 0;

  return (
    <div className="page page--narrow">
      <header className="page__header">
        <div>
          <h1>Criar com IA</h1>
          <p className="muted">Roteiro, imagens da Biblioteca, narração e legendas, montados num projeto que você ajusta no editor.</p>
        </div>
      </header>

      <form className="panel stack" onSubmit={makePlan}>
        <h2 className="step"><span className="step__n" aria-hidden="true">1</span>O que você quer criar</h2>
        <div className="choice-grid" role="radiogroup" aria-label="Como fazer o roteiro">
          {MODES.map(({ id, title, text, icon: Icon }) => (
            <button key={id} type="button" role="radio" aria-checked={mode === id} className={mode === id ? "choice choice--on" : "choice"}
              onClick={() => setMode(id)} disabled={id !== "script" && !llmReady}>
              <Icon size={20} aria-hidden="true" />
              <span className="choice__title">{title}</span>
              <span className="choice__text">{text}</span>
            </button>
          ))}
        </div>
        {status.data && !llmReady && <p className="notes small">{status.data.llm_reason}</p>}
        {mode === "remake" ? (
          <>
            <p className="small muted">Escolha um vídeo pronto que você enviou (por exemplo, um Reels). A IA assiste, entende a mensagem e escreve uma versão nova e melhor, aproveitando trechos dele.</p>
            <label className="field">
              <span>Vídeo para recriar</span>
              <select value={remakeId} onChange={(e) => setRemakeId(e.target.value)}>
                <option value="">Escolha um vídeo da Biblioteca</option>
                {videos.map((v) => <option key={v.id} value={v.id}>{v.title}</option>)}
              </select>
            </label>
            {videos.length === 0 && <p className="small bad">Envie o vídeo na Biblioteca primeiro.</p>}
            <label className="field">
              <span>O que melhorar (opcional)</span>
              <textarea className="textarea" rows={2} maxLength={1000} value={wishes} onChange={(e) => setWishes(e.target.value)}
                placeholder="Ex.: mais dinâmico, com gancho forte no começo e chamada para o WhatsApp no fim." />
            </label>
          </>
        ) : (
        <label className="field">
          <span>{mode === "ai" ? "Descreva o vídeo" : "Nome do vídeo"}</span>
          {mode === "ai" ? (
            <textarea className="textarea" rows={3} maxLength={2000} value={prompt} onChange={(e) => setPrompt(e.target.value)}
              placeholder="Ex.: Vídeo de divulgação da feira de inverno da escola, animado, chamando as famílias." />
          ) : (
            <input maxLength={200} value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder="Ex.: Feira de inverno" />
          )}
        </label>
        )}
        {mode === "script" && (
          <label className="field">
            <span>Roteiro (cada frase vira parte de uma cena)</span>
            <textarea className="textarea" rows={6} maxLength={8000} value={script} onChange={(e) => setScript(e.target.value)} />
          </label>
        )}
        <fieldset className="ratio-picker">
          <legend>Formato</legend>
          {RATIOS.map((r) => (
            <label key={r} className={r === ratio ? "ratio ratio--active" : "ratio"}>
              <input type="radio" name="ratio" value={r} checked={r === ratio} onChange={() => setRatio(r)} />
              <AspectBox ratio={r} size={36} />
              <span>{ASPECT_LABELS[r]}</span>
            </label>
          ))}
        </fieldset>
        {mode !== "script" && (
          <label className="slider">
            <span>Duração</span>
            <input type="range" min={10} max={120} step={5} value={seconds} onChange={(e) => setSeconds(Number(e.target.value))} />
            <output>{seconds} s</output>
          </label>
        )}
        {mode !== "script" && status.data && <p className="small muted">{status.data.usage_terms}</p>}
        {error && !plan && <p role="alert" className="form-error">{error}</p>}
        <div className="row row--end">
          <button type="submit" className="button button--primary"
            disabled={planning || (mode === "remake" ? !remakeId || !llmReady : mode === "ai" ? !prompt.trim() || !llmReady : !script.trim())}>
            {planning ? <Loader2 size={16} className="spin" aria-hidden="true" /> : <Wand2 size={16} aria-hidden="true" />}
            {mode === "remake" ? " Assistir e recriar" : mode === "ai" ? " Escrever roteiro" : " Dividir em cenas"}
          </button>
        </div>
        {planning && (
          <p className="small muted" role="status">
            {planJob?.status === "queued" && "Na fila, começa em instantes. "}
            {mode === "remake" ? "Assistindo ao vídeo e escrevendo a nova versão… pode levar 1 ou 2 minutos." : "Escrevendo o roteiro…"}
            {" "}Pode sair desta tela: o trabalho continua no servidor e aparece aqui quando você voltar.
          </p>
        )}
      </form>

      {plan && (
        <section className="panel stack" aria-label="Roteiro">
          <div className="row row--between">
            <h2 className="step"><span className="step__n" aria-hidden="true">2</span>Revise o roteiro</h2>
            <button type="button" className="button" onClick={startOver} disabled={planning || building}>Começar de novo</button>
          </div>
          <label className="field">
            <span>Nome do projeto</span>
            <input maxLength={255} value={plan.title} onChange={(e) => setPlan({ ...plan, title: e.target.value })} />
          </label>
          {plan.notes && <p className="notes">{plan.notes}</p>}
          <p className="small muted">
            {plan.scenes.length} cenas · cerca de {formatDuration(estimated)}
            {plan.source === "ai" && " · textos entre [colchetes] são para você completar"}
          </p>
          <ol className="scene-list">
            {plan.scenes.map((scene, i) => {
              const asset = scene.asset_id ? thumbs.get(scene.asset_id) : undefined;
              return (
                <li key={i} className="scene">
                  <div className="scene__thumb">{asset ? <AssetThumb asset={asset} /> : <span className="muted small">Sem visual</span>}</div>
                  <div className="stack">
                    <div className="row row--between">
                      <strong>Cena {i + 1}</strong>
                      <div className="row">
                        <button type="button" className="icon-button" aria-label={`Subir cena ${i + 1}`} onClick={() => moveScene(i, -1)} disabled={i === 0}><ArrowUp size={16} /></button>
                        <button type="button" className="icon-button" aria-label={`Descer cena ${i + 1}`} onClick={() => moveScene(i, 1)} disabled={i === plan.scenes.length - 1}><ArrowDown size={16} /></button>
                        <button type="button" className="icon-button" aria-label={`Remover cena ${i + 1}`} onClick={() => setPlan({ ...plan, scenes: plan.scenes.filter((_, j) => j !== i) })} disabled={plan.scenes.length === 1}><Trash2 size={16} /></button>
                      </div>
                    </div>
                    <label className="field">
                      <span>Narração</span>
                      <textarea className="textarea" rows={2} maxLength={600} value={scene.narration} onChange={(e) => setScene(i, { narration: e.target.value })} />
                    </label>
                    <div className="row">
                      <label className="field">
                        <span>Título na tela</span>
                        <input maxLength={80} value={scene.headline} onChange={(e) => setScene(i, { headline: e.target.value })} placeholder="(opcional)" />
                      </label>
                      <label className="field">
                        <span>Visual</span>
                        <select value={scene.asset_id ?? ""} onChange={(e) => setScene(i, { asset_id: e.target.value || null, source_in: null })}>
                          <option value="">Sem foto ou vídeo</option>
                          {plan.materials.map((m) => (
                            <option key={m.id} value={m.id}>{m.kind === "video" ? "🎬" : "🖼"} {m.title}</option>
                          ))}
                        </select>
                      </label>
                    </div>
                    {scene.source_in != null && <p className="small muted">Trecho do vídeo original a partir de {formatDuration(scene.source_in)}</p>}
                  </div>
                </li>
              );
            })}
          </ol>
          <div className="row">
            <button type="button" className="button" onClick={() => setPlan({ ...plan, scenes: [...plan.scenes, { narration: "", headline: "", keywords: [], seconds: 4, asset_id: null }] })} disabled={plan.scenes.length >= 20}>
              <Plus size={16} aria-hidden="true" /> Adicionar cena
            </button>
          </div>
          {plan.materials.length === 0 && <p className="small bad">Sua Biblioteca não tem fotos nem vídeos: o vídeo sairá só com fundo e textos.</p>}

          <h2 className="step"><span className="step__n" aria-hidden="true">3</span>Voz, legendas e música</h2>
          <div className="row">
            <label className="field">
              <span>Narração</span>
              <select value={voiceProvider} onChange={(e) => setVoiceProvider(e.target.value)}>
                <option value="">Sem narração</option>
                {(voiceProviders.data ?? []).filter((p) => p.configured).map((p) => <option key={p.name} value={p.name}>{p.display_name}</option>)}
              </select>
            </label>
            {voiceProvider && (
              <label className="field">
                <span>Voz</span>
                <select value={voice} onChange={(e) => setVoice(e.target.value)} disabled={!voices.length}>
                  {!voices.length && <option value="">{voiceNote ? "Nenhuma voz disponível" : "Carregando vozes…"}</option>}
                  {voices.map((v) => <option key={v.id} value={v.id}>{v.name}{v.language ? ` (${v.language})` : ""}</option>)}
                </select>
              </label>
            )}
            <label className="field">
              <span>Música de fundo</span>
              <select value={music} onChange={(e) => setMusic(e.target.value)}>
                <option value="">Sem música</option>
                {audio.map((a) => <option key={a.id} value={a.id}>{a.title}</option>)}
              </select>
            </label>
          </div>
          {voiceProvider && voiceNote && <p className="small bad">{voiceNote}</p>}
          <label className="field field--inline">
            <input type="checkbox" checked={captions} onChange={(e) => setCaptions(e.target.checked)} />
            <span>Legendas</span>
          </label>
          {error && <p role="alert" className="form-error">{error}</p>}
          {job?.status === "failed" && <p role="alert" className="form-error">{job.error_message}</p>}
          <div className="row row--end">
            <button type="button" className="button button--primary" onClick={() => void build()} disabled={!!building || !plan.title.trim() || (voiceProvider !== "" && !voice)}>
              {building ? <Loader2 size={16} className="spin" aria-hidden="true" /> : <Wand2 size={16} aria-hidden="true" />} Montar vídeo
            </button>
          </div>
          {building && <p className="small muted" role="status">Montando… {Math.round((job?.progress ?? 0) * 100)}%. Pode sair desta tela: a montagem continua.</p>}
        </section>
      )}

      {result && (
        <section className="panel stack" aria-label="Vídeo montado">
          <h2>Pronto: {result.scenes} cenas, {formatDuration(result.duration_seconds)}</h2>
          {result.warnings?.map((w) => <p key={w} className="small bad">{w}</p>)}
          <p className="muted small">O projeto é editável: troque visuais, ajuste textos e exporte quando quiser.</p>
          <div className="row">
            <Link className="button button--primary" to={`/projetos/${result.project_id}/editar`}>Abrir no editor</Link>
          </div>
        </section>
      )}
    </div>
  );
}
