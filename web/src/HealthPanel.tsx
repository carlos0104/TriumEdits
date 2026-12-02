import { useEffect, useState } from "react";
import { fetchHealth, type Health } from "./api";

const LABELS: Record<string, string> = {
  database: "Banco de dados",
  redis: "Fila de tarefas",
  storage: "Armazenamento",
  ffmpeg: "FFmpeg",
};

type State = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; health: Health };

export function HealthPanel() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then((health) => setState({ kind: "ready", health }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setState({ kind: "error", message: error instanceof Error ? error.message : String(error) });
        }
      });
    return () => controller.abort();
  }, []);

  if (state.kind === "loading") return <p className="muted">Verificando o servidor…</p>;
  if (state.kind === "error") {
    return <p role="alert" className="status status--bad">Servidor indisponível ({state.message}).</p>;
  }

  return (
    <section aria-label="Estado do servidor" className="panel">
      <h2>{state.health.ok ? "Servidor pronto" : "Servidor com problemas"}</h2>
      <ul className="health-list">
        {Object.entries(state.health.components).map(([name, component]) => (
          <li key={name} className={component.ok ? "status status--ok" : "status status--bad"}>
            <span>{LABELS[name] ?? name}</span>
            <span>{component.ok ? "ok" : "falha"}{component.detail ? ` · ${component.detail}` : ""}</span>
          </li>
        ))}
      </ul>
      <p className="muted">API v{state.health.version}</p>
    </section>
  );
}
