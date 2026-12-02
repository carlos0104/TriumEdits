import { useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";
import { ApiError } from "../api";
import { useAuth } from "../auth";
import { Lockup } from "../components/Logo";
import { ThemeToggle } from "../components/ThemeToggle";

export function LoginPage() {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(email, password);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Não foi possível entrar.");
      setPassword("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login">
      <div className="login__theme">
        <ThemeToggle />
      </div>
      <form className="login__card" onSubmit={submit}>
        <div className="login__brand">
          <h1><Lockup width={220} /></h1>
        </div>
        <p className="muted">Entre com a conta criada pelo administrador.</p>
        <label className="field">
          <span>E-mail</span>
          <input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="field">
          <span>Senha</span>
          <input
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        {error && (
          <p role="alert" className="form-error">
            {error}
          </p>
        )}
        <button type="submit" className="button button--primary button--block" disabled={busy}>
          {busy && <Loader2 size={16} className="spin" aria-hidden="true" />} Entrar
        </button>
      </form>
    </main>
  );
}
