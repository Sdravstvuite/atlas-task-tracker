import { FormEvent, useState } from "react";
import { useAuth } from "../auth/AuthContext";

export default function LoginPage() {
  const { login } = useAuth();
  const [email, setEmail] = useState("admin@example.com");
  const [password, setPassword] = useState("admin12345");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await login(email, password);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="center">
      <form className="card login" onSubmit={onSubmit}>
        <h1>Atlas</h1>
        <p className="muted">Вход в таск-трекер</p>
        <label>Почта</label>
        <input value={email} onChange={(e) => setEmail(e.target.value)} type="email" />
        <label>Пароль</label>
        <input value={password} onChange={(e) => setPassword(e.target.value)} type="password" />
        {error && <div className="error">{error}</div>}
        <button className="btn primary" disabled={busy} type="submit">
          {busy ? "…" : "Войти"}
        </button>
      </form>
    </div>
  );
}
