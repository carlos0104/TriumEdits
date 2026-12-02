export type ComponentHealth = { ok: boolean; detail: string };
export type Health = { ok: boolean; version: string; components: Record<string, ComponentHealth> };

export async function fetchHealth(signal?: AbortSignal): Promise<Health> {
  const response = await fetch("/api/v2/health", { signal });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return (await response.json()) as Health;
}
