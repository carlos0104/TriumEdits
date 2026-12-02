// Thin client for /api/v2. The session lives in an HttpOnly cookie the page
// cannot read; every request carries the CSRF header the API requires.

export const CSRF_HEADER = "x-trium-csrf";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public detail: unknown = null,
  ) {
    super(message);
  }
}

let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(handler: (() => void) | null) {
  onUnauthorized = handler;
}

function messageFrom(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && "message" in detail) return String((detail as { message: unknown }).message);
  if (status === 403) return "Acesso recusado pelo servidor (403). Recarregue a página e tente de novo.";
  if (status === 422) return "Dados inválidos.";
  if (status >= 500) return "O servidor encontrou um erro. Tente novamente.";
  return `Erro ${status}`;
}

type Options = { method?: string; json?: unknown; signal?: AbortSignal };

export async function api<T>(path: string, { method = "GET", json, signal }: Options = {}): Promise<T> {
  const headers: Record<string, string> = { [CSRF_HEADER]: "1" };
  if (json !== undefined) headers["content-type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(`/api/v2${path}`, {
      method,
      headers,
      body: json === undefined ? undefined : JSON.stringify(json),
      credentials: "same-origin",
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError(0, "Sem conexão com o servidor.");
  }
  if (response.status === 204) return undefined as T;
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/auth/login")) onUnauthorized?.();
    throw new ApiError(response.status, messageFrom(response.status, body), (body as { detail?: unknown })?.detail);
  }
  return body as T;
}

/** Multipart upload with progress (fetch has no upload progress events). */
export function uploadFile(
  file: File,
  folderId: string | null,
  onProgress: (fraction: number) => void,
): Promise<UploadResult> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("file", file);
    if (folderId) form.append("folder_id", folderId);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/v2/media");
    xhr.setRequestHeader(CSRF_HEADER, "1");
    xhr.upload.onprogress = (event) => event.lengthComputable && onProgress(event.loaded / event.total);
    xhr.onerror = () => reject(new ApiError(0, "Falha de conexão durante o envio."));
    xhr.onload = () => {
      let body: unknown = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        /* non-JSON error page */
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as UploadResult);
      else {
        if (xhr.status === 401) onUnauthorized?.();
        reject(new ApiError(xhr.status, messageFrom(xhr.status, body)));
      }
    };
    xhr.send(form);
  });
}

// --- types mirrored from the API ---------------------------------------------

export type User = { id: string; email: string; display_name: string; role: string };

export type MediaKind = "video" | "image" | "audio" | "font" | "other";

export type Asset = {
  id: string;
  title: string;
  kind: MediaKind;
  source: string;
  status: "processing" | "ready" | "failed";
  original_filename: string | null;
  mime_type: string;
  size_bytes: number;
  duration_seconds: number | null;
  width: number | null;
  height: number | null;
  fps: number | null;
  has_audio: boolean | null;
  folder_id: string | null;
  tags: string[];
  error_message: string | null;
  content_url: string;
  thumbnail_url: string | null;
  created_at: string;
  updated_at: string;
};

export type AssetPage = { items: Asset[]; total: number };
export type UploadResult = { asset: Asset; job_id: string | null; duplicate: boolean };
export type Folder = { id: string; name: string; parent_id: string | null; asset_count: number };
export type TagCount = { name: string; asset_count: number };

export type AspectRatio = "9:16" | "1:1" | "4:5" | "16:9";

export type ProjectSummary = {
  id: string;
  title: string;
  kind: "video" | "design";
  /** "9:16" etc. for videos; the reduced ratio (or W×H) of the canvas for designs. */
  aspect_ratio: string;
  duration_seconds: number;
  revision: number;
  created_at: string;
  updated_at: string;
};

export type ProjectDocument = {
  schema_version: number;
  canvas: { aspect_ratio: AspectRatio; width: number; height: number; fps: number; background: string };
  tracks: { id: string; kind: string; name: string; clips: unknown[] }[];
};

export type DesignDocumentSummary = {
  schema_version: number;
  type: "design";
  canvas: { width: number; height: number; background: string; preset: string | null };
  layers: { id: string; type: string }[];
};

export type Project = ProjectSummary & { document: ProjectDocument | DesignDocumentSummary };
export type DesignPreset = { id: string; label: string; width: number; height: number };

export function isDesignDocument(doc: Project["document"]): doc is DesignDocumentSummary {
  return (doc as DesignDocumentSummary).type === "design";
}

/** Where a project opens for editing. */
export function editorPath(p: { id: string; kind: string }): string {
  return p.kind === "design" ? `/projetos/${p.id}/arte` : `/projetos/${p.id}/editar`;
}
export type ProjectPage = { items: ProjectSummary[]; total: number };
export type Revision = { number: number; message: string | null; created_at: string };

export type Job = {
  id: string;
  kind: string;
  status: "queued" | "running" | "succeeded" | "failed" | "cancelled";
  progress: number;
  stage: string | null;
  error_message: string | null;
  created_at: string;
};

export type Dashboard = {
  totals: { projects: number; media: number; storage_bytes: number };
  recent_projects: ProjectSummary[];
  recent_media: Asset[];
  active_jobs: Job[];
};

export type ComponentHealth = { ok: boolean; detail: string };
export type Health = { ok: boolean; version: string; components: Record<string, ComponentHealth> };

export async function fetchHealth(signal?: AbortSignal): Promise<Health> {
  const response = await fetch("/api/v2/health", { signal });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return (await response.json()) as Health;
}

export type ExportJob = Job & { result?: Record<string, unknown> | null };
export type ExportItem = { id: string; revision: number; quality: string; preset: string | null; format: string; summary: string | null; created_at: string; job: ExportJob | null; asset: Asset | null };
export type Quality = { id: string; label: string };

export type AnalysisState = {
  status: "none" | "running" | "ready" | "failed";
  analysis: { silences: [number, number][]; scenes: number[]; energy: number[]; window: number } | null;
  job: Job | null;
};
export type TranscriptState = {
  status: "none" | "running" | "ready" | "failed";
  transcript: { language: string; words: { start: number; end: number; text: string }[] } | null;
  job: Job | null;
};

/** Start (or reuse) a server-side job and poll until it finishes. */
export async function runUntilReady<T extends { status: string; job: Job | null }>(
  path: string,
  body: unknown,
  onProgress?: (state: T) => void,
): Promise<T> {
  let state = await api<T>(path, { method: "POST", json: body });
  while (state.status === "running") {
    onProgress?.(state);
    await new Promise((r) => setTimeout(r, 1500));
    state = await api<T>(path);
  }
  return state;
}
