import { useState, type ChangeEvent, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { api } from "../api/endpoints";
import { useAuth } from "../auth/AuthContext";
import { homeFor } from "../auth/token";

export function RegisterPage() {
  const { login, status, user } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ full_name: "", email: "", password: "", confirm: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (status === "authenticated" && user) return <Navigate to={homeFor(user.role)} replace />;

  const set = (k: keyof typeof form) => (e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (form.password !== form.confirm) {
      setError("Passwords do not match");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      // The server validates email/password rules; its messages are shown as-is.
      await api.register({ full_name: form.full_name, email: form.email.trim(), password: form.password });
      try {
        const u = await login(form.email.trim(), form.password);
        navigate(homeFor(u.role), { replace: true });
      } catch {
        navigate("/login", { replace: true, state: { registered: form.email.trim() } });
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-card card">
      <h1>Create a customer account</h1>
      <form onSubmit={submit} className="form">
        <label>
          Full name
          <input autoComplete="name" required maxLength={120} value={form.full_name} onChange={set("full_name")} />
        </label>
        <label>
          Email
          <input type="email" autoComplete="email" required value={form.email} onChange={set("email")} />
        </label>
        <label>
          Password
          <input
            type="password"
            autoComplete="new-password"
            required
            minLength={8}
            maxLength={72}
            value={form.password}
            onChange={set("password")}
          />
          <small className="muted">At least 8 characters.</small>
        </label>
        <label>
          Confirm password
          <input type="password" autoComplete="new-password" required value={form.confirm} onChange={set("confirm")} />
        </label>
        {error && (
          <p className="field-error" role="alert">
            {error}
          </p>
        )}
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? "Creating account…" : "Create account"}
        </button>
      </form>
      <p className="muted">
        Already registered? <Link to="/login">Sign in</Link>
      </p>
    </div>
  );
}
