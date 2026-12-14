import { Link, useLocation, useParams } from "react-router-dom";
import { api } from "../../api/endpoints";
import { useAuth } from "../../auth/AuthContext";
import { Conversation } from "../../components/Conversation";
import { ErrorBox, FinalValue, PriorityText, Spinner, StatusBadge } from "../../components/ui";
import { formatDateTime } from "../../lib/format";
import { useAsync } from "../../lib/useAsync";

// Customer view: renders only CustomerTicket fields (final, agent-set values). Model
// recommendations are never requested in the type here and the API nulls them for customers.
export function CustomerTicketPage() {
  const id = Number(useParams().id);
  const { user } = useAuth();
  const created = (useLocation().state as { created?: boolean } | null)?.created;
  const { data: t, error, reload } = useAsync(() => api.customerTicket(id), [id]);

  if (!Number.isInteger(id)) return <ErrorBox error="Invalid ticket id" />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!t || !user) return <Spinner label="Loading ticket" />;

  return (
    <section>
      <p>
        <Link to="/portal/tickets">← My tickets</Link>
      </p>
      {created && <p className="notice notice-ok">Ticket submitted. A support agent will review it.</p>}
      <div className="page-head">
        <h1>
          <span className="ticket-id">#{t.id}</span> {t.subject}
        </h1>
        <StatusBadge status={t.status} />
      </div>

      <div className="grid-2">
        <div className="stack">
          <section className="card">
            <h2>Your request</h2>
            <p className="pre">{t.description}</p>
          </section>
          {t.resolution && (
            <section className="card card-accent">
              <h2>Resolution</h2>
              <p className="pre">{t.resolution}</p>
            </section>
          )}
          <Conversation
            ticketId={t.id}
            meId={user.id}
            customerId={t.customer?.id ?? null}
            staff={false}
          />
        </div>

        <aside className="card">
          <h2>Details</h2>
          <dl className="details">
            <dt>Status</dt>
            <dd>
              <StatusBadge status={t.status} />
            </dd>
            <dt>Category</dt>
            <dd>
              <FinalValue value={t.category} pending="Awaiting review" />
            </dd>
            <dt>Priority</dt>
            <dd>
              <FinalValue value={t.priority && <PriorityText priority={t.priority} />} pending="Awaiting review" />
            </dd>
            <dt>Assigned to</dt>
            <dd>
              <FinalValue value={t.assigned_agent?.full_name ?? null} pending="Not yet assigned" />
            </dd>
            <dt>Submitted</dt>
            <dd>{formatDateTime(t.created_at)}</dd>
            <dt>Last update</dt>
            <dd>{formatDateTime(t.updated_at)}</dd>
            {t.resolved_at && (
              <>
                <dt>Resolved</dt>
                <dd>{formatDateTime(t.resolved_at)}</dd>
              </>
            )}
          </dl>
        </aside>
      </div>
    </section>
  );
}
