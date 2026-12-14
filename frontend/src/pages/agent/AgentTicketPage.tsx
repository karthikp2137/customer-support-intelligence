import { useEffect, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../../api/endpoints";
import {
  PRIORITIES,
  SENTIMENTS,
  TICKET_STATUSES,
  type AgentTicket,
  type PredictionTask,
  type TicketStatus,
  type TicketUpdate,
} from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Conversation } from "../../components/Conversation";
import { RecommendationDetail } from "../../components/Recommendation";
import { DemoBadge, ErrorBox, FinalValue, Spinner, StatusBadge } from "../../components/ui";
import { capitalize, formatDateTime, statusLabel } from "../../lib/format";
import { useAsync } from "../../lib/useAsync";

const OTHER = "__other__";

export function AgentTicketPage() {
  const id = Number(useParams().id);
  const { user } = useAuth();
  const ticket = useAsync(() => api.agentTicket(id), [id]);
  const info = useAsync(() => api.mlInfo(), []);
  const agents = useAsync(() => api.agents(), []);

  if (!Number.isInteger(id)) return <ErrorBox error="Invalid ticket id" />;
  if (ticket.error) return <ErrorBox error={ticket.error} onRetry={ticket.reload} />;
  if (!ticket.data || !user) return <Spinner label="Loading ticket" />;
  const t = ticket.data;

  return (
    <section>
      <p>
        <Link to="/agent/tickets">← All tickets</Link>
      </p>
      <div className="page-head">
        <h1>
          <span className="ticket-id">#{t.id}</span> {t.subject}
        </h1>
        <span className="badges">
          {t.source === "demo" && <DemoBadge />}
          <StatusBadge status={t.status} />
        </span>
      </div>
      {t.source === "demo" && (
        <p className="notice small" role="note">
          Synthetic demo ticket created by the demo-data seeder. The customer, conversation and agent decisions are
          invented; the recommendations are real output of the trained models on this text.
        </p>
      )}
      <p className="muted small">
        From {t.customer ? `${t.customer.full_name} (${t.customer.email})` : "an imported dataset record"} · created{" "}
        {formatDateTime(t.created_at)}
      </p>

      <div className="grid-2 grid-agent">
        <div className="stack">
          <section className="card">
            <h2>Customer message</h2>
            <p className="pre">{t.description}</p>
          </section>
          <Conversation
            ticketId={t.id}
            meId={user.id}
            customerId={t.customer?.id ?? null}
            staff
            suggestedReply={t.suggested_response}
          />
        </div>
        <div className="stack">
          <TriagePanel ticket={t} categories={info.data?.labels?.category ?? []} onSaved={ticket.setData} />
          <WorkflowPanel ticket={t} agents={agents.data ?? []} onSaved={ticket.setData} />
        </div>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------------------------------------

function TriagePanel({
  ticket: t,
  categories,
  onSaved,
}: {
  ticket: AgentTicket;
  categories: string[];
  onSaved: (t: AgentTicket) => void;
}) {
  const [cat, setCat] = useState(t.category ?? "");
  const [otherCat, setOtherCat] = useState("");
  const [prio, setPrio] = useState<string>(t.priority ?? "");
  const [sent, setSent] = useState<string>(t.sentiment ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);

  // Re-sync the form when the server copy changes (after a save or re-prediction). Keyed on the
  // label *contents* so unrelated parent re-renders don't wipe an agent's unsaved edits.
  const categoriesKey = categories.join("\u0000");
  useEffect(() => {
    const known = !t.category || categories.includes(t.category);
    setCat(known ? (t.category ?? "") : OTHER);
    setOtherCat(known ? "" : (t.category ?? ""));
    setPrio(t.priority ?? "");
    setSent(t.sentiment ?? "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [t.category, t.priority, t.sentiment, categoriesKey]);

  const d = t.prediction_details;
  const catValue = cat === OTHER ? otherCat.trim() : cat;
  const changes: TicketUpdate = {};
  if (catValue && catValue !== (t.category ?? "")) changes.category = catValue;
  if (prio && prio !== (t.priority ?? "")) changes.priority = prio as TicketUpdate["priority"];
  if (sent && sent !== (t.sentiment ?? "")) changes.sentiment = sent as TicketUpdate["sentiment"];
  const dirty = Object.keys(changes).length > 0;

  async function save(body: TicketUpdate, message: string) {
    setBusy(true);
    setError(null);
    setSaved(null);
    try {
      onSaved(await api.updateTicket(t.id, body));
      setSaved(message);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function repredict() {
    setBusy(true);
    setError(null);
    try {
      onSaved(await api.repredict(t.id));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const rows: { task: PredictionTask; title: string; final: string | null; control: ReactNode; use: () => void }[] = [
    {
      task: "category",
      title: "Category",
      final: t.category,
      use: () => d && setCat(categories.includes(d.category.label) ? d.category.label : OTHER),
      control: (
        <>
          <select aria-label="Final category" value={cat} onChange={(e) => setCat(e.target.value)}>
            <option value="" disabled={!!t.category}>
              — Not decided —
            </option>
            {categories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
            <option value={OTHER}>Other (type a category)…</option>
          </select>
          {cat === OTHER && (
            <input
              aria-label="Custom category"
              placeholder="e.g. Shipping"
              maxLength={60}
              value={otherCat}
              onChange={(e) => setOtherCat(e.target.value)}
            />
          )}
        </>
      ),
    },
    {
      task: "priority",
      title: "Priority",
      final: t.priority,
      use: () => d && setPrio(d.priority.label),
      control: (
        <select aria-label="Final priority" value={prio} onChange={(e) => setPrio(e.target.value)}>
          <option value="" disabled={!!t.priority}>
            — Not decided —
          </option>
          {PRIORITIES.map((p) => (
            <option key={p} value={p}>
              {capitalize(p)}
            </option>
          ))}
        </select>
      ),
    },
    {
      task: "sentiment",
      title: "Sentiment",
      final: t.sentiment,
      use: () => d && setSent(d.sentiment.label),
      control: (
        <select aria-label="Final sentiment" value={sent} onChange={(e) => setSent(e.target.value)}>
          <option value="" disabled={!!t.sentiment}>
            — Not decided —
          </option>
          {SENTIMENTS.map((s) => (
            <option key={s} value={s}>
              {capitalize(s)}
            </option>
          ))}
        </select>
      ),
    },
  ];

  return (
    <section className="card">
      <div className="card-head">
        <h2>Triage</h2>
        {t.reviewed_at ? (
          <span className="badge badge-reviewed" title={formatDateTime(t.reviewed_at)}>
            Reviewed by {t.reviewed_by?.full_name ?? "an agent"}
          </span>
        ) : (
          <span className="badge badge-pending">Needs review</span>
        )}
      </div>
      <p className="muted small">
        Model output is a <strong>recommendation only</strong>. Final values change only when you save them.
      </p>

      {!d ? (
        <div className="notice">
          <p>No model recommendations for this ticket (models were unavailable when it was created).</p>
          <button type="button" className="btn btn-small" onClick={repredict} disabled={busy}>
            Run models now
          </button>
        </div>
      ) : null}

      {rows.map((r) => (
        <div key={r.task} className="triage-row">
          <h3>{r.title}</h3>
          <div className="triage-cols">
            <div className="triage-rec">
              <div className="col-label">Model recommendation</div>
              {d ? <RecommendationDetail p={d[r.task]} /> : <span className="muted small">None</span>}
              {r.task === "sentiment" && d && (
                <p className="notice notice-warn small" role="note">
                  Experimental: the sentiment model was trained on airline-customer tweets and has{" "}
                  <strong>not been validated on support tickets</strong>. It tends to label problem reports as negative.
                </p>
              )}
              {r.task !== "sentiment" && d && (
                <p className="muted small">Trained on a synthetic IT/software ticket dataset, not on real e-commerce tickets.</p>
              )}
            </div>
            <div className="triage-final">
              <div className="col-label">Final decision</div>
              <div className="final-current">
                Current: <FinalValue value={r.final && (r.task === "category" ? r.final : capitalize(r.final))} pending="not decided" />
              </div>
              {r.control}
              {d && (
                <button type="button" className="btn btn-small btn-ghost" onClick={r.use}>
                  Use recommendation
                </button>
              )}
            </div>
          </div>
        </div>
      ))}

      {error && (
        <p className="field-error" role="alert">
          {error}
        </p>
      )}
      {saved && (
        <p className="notice notice-ok" role="status">
          {saved}
        </p>
      )}
      <div className="actions actions-spread">
        <button
          type="button"
          className="btn"
          disabled={busy || !d}
          title="Copies the model's recommendations into the final values"
          onClick={() => save({ accept_predictions: true }, "All recommendations accepted.")}
        >
          Accept all recommendations
        </button>
        <button type="button" className="btn btn-primary" disabled={busy || !dirty} onClick={() => save(changes, "Decisions saved.")}>
          {busy ? "Saving…" : "Save decisions"}
        </button>
      </div>
      {d && (
        <p className="muted small">
          Model version {t.model_version} · predicted {formatDateTime(t.predicted_at)}{" "}
          <button type="button" className="link-button" onClick={repredict} disabled={busy}>
            Re-run models
          </button>
        </p>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------------------------

function WorkflowPanel({
  ticket: t,
  agents,
  onSaved,
}: {
  ticket: AgentTicket;
  agents: { id: number; full_name: string }[];
  onSaved: (t: AgentTicket) => void;
}) {
  const [status, setStatus] = useState<TicketStatus>(t.status);
  const [assignee, setAssignee] = useState<string>(t.assigned_agent ? String(t.assigned_agent.id) : "");
  const [resolution, setResolution] = useState(t.resolution ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    setStatus(t.status);
    setAssignee(t.assigned_agent ? String(t.assigned_agent.id) : "");
    setResolution(t.resolution ?? "");
  }, [t.status, t.assigned_agent, t.resolution]);

  const changes: TicketUpdate = {};
  if (status !== t.status) changes.status = status;
  if (assignee !== (t.assigned_agent ? String(t.assigned_agent.id) : "")) changes.assigned_agent_id = assignee ? Number(assignee) : null;
  if (resolution.trim() !== (t.resolution ?? "")) changes.resolution = resolution.trim() || null;
  const dirty = Object.keys(changes).length > 0;

  async function save() {
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      onSaved(await api.updateTicket(t.id, changes));
      setSaved(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <h2>Workflow</h2>
      <div className="form">
        <label>
          Status
          <select value={status} onChange={(e) => setStatus(e.target.value as TicketStatus)}>
            {TICKET_STATUSES.map((s) => (
              <option key={s} value={s}>
                {statusLabel(s)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Assigned agent
          <select value={assignee} onChange={(e) => setAssignee(e.target.value)}>
            <option value="">Unassigned</option>
            {t.assigned_agent && !agents.some((a) => a.id === t.assigned_agent?.id) && (
              // e.g. an inactive demo agent: show who it is, but it can't be chosen again once changed
              <option value={t.assigned_agent.id} disabled>
                {t.assigned_agent.full_name} (inactive)
              </option>
            )}
            {agents.map((a) => (
              <option key={a.id} value={a.id}>
                {a.full_name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Resolution (visible to the customer)
          <textarea rows={4} maxLength={5000} value={resolution} onChange={(e) => setResolution(e.target.value)} />
        </label>
        {error && (
          <p className="field-error" role="alert">
            {error}
          </p>
        )}
        {saved && !dirty && (
          <p className="notice notice-ok" role="status">
            Saved.
          </p>
        )}
        <div className="actions">
          <button type="button" className="btn btn-primary" disabled={busy || !dirty} onClick={save}>
            {busy ? "Saving…" : "Save workflow"}
          </button>
        </div>
        {t.resolved_at && <p className="muted small">Resolved {formatDateTime(t.resolved_at)}</p>}
      </div>
    </section>
  );
}
