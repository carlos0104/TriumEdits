import { useEffect, useRef, useState } from "react";
import { api, type Job } from "./api";

export type JobWithResult<R = Record<string, unknown>> = Job & { result?: R | null };

/** What each background task is called on screen. */
export const JOB_LABELS: Record<string, string> = {
  "media.probe": "Analisando arquivo",
  "media.analyze": "Analisando vídeo",
  "media.transcribe": "Transcrevendo áudio",
  "render.export": "Exportando vídeo",
  "reels.create": "Criando Reels",
  "voice.generate": "Gerando narração",
  "creator.plan": "Escrevendo roteiro",
  "creator.remake": "Recriando vídeo",
  "creator.build": "Montando vídeo",
  "images.brand_art": "Criando arte",
};

/** Where to go to see a task's result. */
export const JOB_PAGES: Record<string, string> = {
  "creator.plan": "/criar",
  "creator.remake": "/criar",
  "creator.build": "/criar",
  "reels.create": "/reels",
  "voice.generate": "/voz",
  "media.probe": "/biblioteca",
  "images.brand_art": "/projetos",
};

export const isActive = (job: Job | null | undefined) => !!job && (job.status === "queued" || job.status === "running");

/** Follow a background task by id until it ends. Survives leaving and coming back (the id is saved by the caller). */
export function useJob<R>(jobId: string | null, onDone?: (job: JobWithResult<R>) => void) {
  const [job, setJob] = useState<JobWithResult<R> | null>(null);
  const done = useRef(onDone);
  done.current = onDone;

  useEffect(() => {
    setJob(null);
    if (!jobId) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let misses = 0;
    const tick = async () => {
      try {
        const current = await api<JobWithResult<R>>(`/jobs/${jobId}`);
        if (stopped) return;
        misses = 0;
        setJob(current);
        if (isActive(current)) timer = setTimeout(tick, 2000);
        else done.current?.(current);
      } catch {
        if (stopped) return;
        misses += 1;
        if (misses < 30) timer = setTimeout(tick, 4000);
      }
    };
    void tick();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [jobId]);

  return job;
}

/** Small per-browser memory (form drafts). Never throws. */
export function loadDraft<T>(key: string): Partial<T> {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as Partial<T>) : {};
  } catch {
    return {};
  }
}

export function saveDraft(key: string, value: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* private window or storage full: the page still works */
  }
}
