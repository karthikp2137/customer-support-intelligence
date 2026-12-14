import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../../api/endpoints";

export function NewTicketPage() {
  const navigate = useNavigate();
  const [subject, setSubject] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const t = await api.createTicket({ subject, description });
      navigate(`/portal/tickets/${t.id}`, { replace: true, state: { created: true } });
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <section className="narrow">
      <h1>New support ticket</h1>
      <form onSubmit={submit} className="form card">
        <label>
          Subject
          <input required minLength={3} maxLength={200} value={subject} onChange={(e) => setSubject(e.target.value)} />
        </label>
        <label>
          Describe the problem
          <textarea
            required
            minLength={10}
            maxLength={5000}
            rows={8}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="What happened, when, and any order or reference numbers."
          />
          <small className="muted">{description.length} / 5000</small>
        </label>
        {error && (
          <p className="field-error" role="alert">
            {error}
          </p>
        )}
        <div className="actions">
          <button type="button" className="btn" onClick={() => navigate(-1)} disabled={busy}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? "Submitting…" : "Submit ticket"}
          </button>
        </div>
      </form>
    </section>
  );
}
