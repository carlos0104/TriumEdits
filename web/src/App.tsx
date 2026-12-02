import { HealthPanel } from "./HealthPanel";

export function App() {
  return (
    <main className="shell">
      <header className="brand">
        <span className="brand__mark" aria-hidden="true">▶</span>
        <h1>TriumEdits</h1>
      </header>
      <p className="muted">
        Fundação da plataforma. Dashboard, biblioteca e editores chegam nas próximas fases.
      </p>
      <HealthPanel />
    </main>
  );
}
