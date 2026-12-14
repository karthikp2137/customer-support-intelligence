import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../api/endpoints";
import { TICKET_STATUSES, type TicketStatus } from "../../api/types";
import { EmptyState, ErrorBox, FinalValue, Pagination, Spinner, StatusBadge } from "../../components/ui";
import { formatRelative, statusLabel } from "../../lib/format";
import { useAsync } from "../../lib/useAsync";

const LIMIT = 10;

export function MyTicketsPage() {
  const [params, setParams] = useSearchParams();
  const status = (params.get("status") as TicketStatus | null) ?? undefined;
  const offset = Number(params.get("offset") ?? 0) || 0;

  const { data, error, loading, reload } = useAsync(
    (signal) => api.myTickets({ status, limit: LIMIT, offset }, signal),
    [status, offset],
  );

  const update = (k: string, v: string | null) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v);
    else next.delete(k);
    if (k !== "offset") next.delete("offset");
    setParams(next);
  };

  return (
    <section>
      <div className="page-head">
        <h1>My tickets</h1>
        <Link to="/portal/tickets/new" className="btn btn-primary">
          New ticket
        </Link>
      </div>

      <div className="filters">
        <label>
          Status
          <select value={status ?? ""} onChange={(e) => update("status", e.target.value || null)}>
            <option value="">All</option>
            {TICKET_STATUSES.map((s) => (
              <option key={s} value={s}>
                {statusLabel(s)}
              </option>
            ))}
          </select>
        </label>
      </div>

      {error ? (
        <ErrorBox error={error} onRetry={reload} />
      ) : !data ? (
        <Spinner label="Loading your tickets" />
      ) : data.items.length === 0 ? (
        <EmptyState title={status ? "No tickets with this status" : "You have no tickets yet"}>
          {!status && <Link to="/portal/tickets/new">Submit your first ticket</Link>}
        </EmptyState>
      ) : (
        <div className={loading ? "refreshing" : undefined}>
          <ul className="ticket-cards">
            {data.items.map((t) => (
              <li key={t.id} className="card ticket-card">
                <Link to={`/portal/tickets/${t.id}`} className="ticket-link">
                  <div className="ticket-card-head">
                    <span className="ticket-id">#{t.id}</span>
                    <StatusBadge status={t.status} />
                  </div>
                  <h2 className="ticket-subject">{t.subject}</h2>
                  <p className="muted small">
                    Submitted {formatRelative(t.created_at)} · Category:{" "}
                    <FinalValue value={t.category} pending="awaiting review" />
                  </p>
                </Link>
              </li>
            ))}
          </ul>
          <Pagination total={data.total} limit={LIMIT} offset={offset} onChange={(o) => update("offset", String(o))} />
        </div>
      )}
    </section>
  );
}
