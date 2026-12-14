import { useState, type FormEvent } from "react";
import { api } from "../api/endpoints";
import type { CommentOut } from "../api/types";
import { formatDateTime } from "../lib/format";
import { useAsync } from "../lib/useAsync";
import { EmptyState, ErrorBox, Spinner } from "./ui";

interface Props {
  ticketId: number;
  meId: number;
  customerId: number | null;
  staff: boolean;
  /** Staff only: template text the agent can insert and edit before sending. */
  suggestedReply?: string | null;
  disabledReason?: string | null;
}

function authorLabel(c: CommentOut, meId: number, customerId: number | null, staff: boolean) {
  if (!c.author) return "Deleted user";
  if (c.author.id === meId) return "You";
  if (c.author.id === customerId) return staff ? `${c.author.full_name} (customer)` : c.author.full_name;
  return staff ? c.author.full_name : `Support team · ${c.author.full_name}`;
}

export function Conversation({ ticketId, meId, customerId, staff, suggestedReply, disabledReason }: Props) {
  const { data, error, loading, reload, setData } = useAsync(() => api.comments(ticketId), [ticketId]);
  const [body, setBody] = useState("");
  const [internal, setInternal] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);

  async function send(e: FormEvent) {
    e.preventDefault();
    if (!body.trim()) return;
    setBusy(true);
    setSendError(null);
    try {
      const c = await api.addComment(ticketId, body.trim(), staff && internal);
      setData([...(data ?? []), c]);
      setBody("");
      setInternal(false);
    } catch (err) {
      setSendError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <h2>Conversation</h2>
      {error ? (
        <ErrorBox error={error} onRetry={reload} />
      ) : loading && !data ? (
        <Spinner label="Loading messages" />
      ) : !data || data.length === 0 ? (
        <EmptyState title="No messages yet">
          {staff ? "Reply to the customer or add an internal note below." : "Our team will reply here."}
        </EmptyState>
      ) : (
        <ol className="messages">
          {data.map((c) => (
            <li key={c.id} className={`message${c.is_internal ? " message-internal" : ""}${c.author?.id === meId ? " message-mine" : ""}`}>
              <div className="message-meta">
                <strong>{authorLabel(c, meId, customerId, staff)}</strong>
                {c.is_internal && <span className="badge badge-internal">Internal note</span>}
                <span className="muted small">{formatDateTime(c.created_at)}</span>
              </div>
              <p className="message-body">{c.body}</p>
            </li>
          ))}
        </ol>
      )}

      {disabledReason ? (
        <p className="muted small">{disabledReason}</p>
      ) : (
        <form onSubmit={send} className="form composer">
          <label>
            {staff ? (internal ? "Internal note (agents only)" : "Reply to customer") : "Add a message"}
            <textarea rows={staff ? 6 : 4} maxLength={5000} value={body} onChange={(e) => setBody(e.target.value)} />
          </label>
          {sendError && (
            <p className="field-error" role="alert">
              {sendError}
            </p>
          )}
          <div className="actions actions-spread">
            <div className="actions">
              {staff && (
                <label className="checkbox">
                  <input type="checkbox" checked={internal} onChange={(e) => setInternal(e.target.checked)} />
                  Internal note
                </label>
              )}
              {staff && suggestedReply && !internal && (
                <button type="button" className="btn btn-small" onClick={() => setBody(suggestedReply)}>
                  Insert suggested reply
                </button>
              )}
            </div>
            <button type="submit" className="btn btn-primary" disabled={busy || !body.trim()}>
              {busy ? "Sending…" : staff && internal ? "Add note" : "Send"}
            </button>
          </div>
          {staff && suggestedReply && !internal && (
            <p className="muted small">
              The suggested reply is a fixed template chosen from the ticket's category. Review and edit it before sending.
            </p>
          )}
        </form>
      )}
    </section>
  );
}
