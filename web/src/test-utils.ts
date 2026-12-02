import { vi } from "vitest";

type Handler = (init: RequestInit | undefined, url: URL) => unknown;

/** Route fetch calls by "METHOD /path" to handlers returning [status, body] or a body. */
export function mockApi(routes: Record<string, Handler>) {
  const calls: { method: string; path: string; init?: RequestInit }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    const method = init?.method ?? "GET";
    calls.push({ method, path: url.pathname, init });
    const handler = routes[`${method} ${url.pathname}`];
    if (!handler) return new Response(JSON.stringify({ detail: "não encontrado" }), { status: 404 });
    const out = handler(init, url);
    const [status, body] = Array.isArray(out) && typeof out[0] === "number" ? (out as [number, unknown]) : [200, out];
    return status === 204 ? new Response(null, { status }) : new Response(JSON.stringify(body), { status });
  });
  vi.stubGlobal("fetch", fetchMock);
  return calls;
}

export const USER = { id: "u1", email: "carlos@triumedits.dev", display_name: "Carlos", role: "admin" };

export function asset(overrides: Record<string, unknown> = {}) {
  return {
    id: "a1",
    title: "praia",
    kind: "video",
    source: "upload",
    status: "ready",
    original_filename: "praia.mp4",
    mime_type: "video/mp4",
    size_bytes: 1048576,
    duration_seconds: 12.4,
    width: 1920,
    height: 1080,
    fps: 30,
    has_audio: true,
    folder_id: null,
    tags: [],
    error_message: null,
    content_url: "/api/v2/media/a1/content",
    thumbnail_url: "/api/v2/media/a1/thumbnail",
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    ...overrides,
  };
}
