import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../api/endpoints";
import { PRIORITIES, SENTIMENTS, TICKET_STATUSES, type Priority, type Sentiment, type TicketStatus } from "../../api/types";
import { SuggestedInline } from "../../components/Recommendation";
import { DemoBadge, EmptyState, ErrorBox, FinalValue, Pagination, PriorityText, Spinner, StatusBadge } from "../../components/ui";
import { capitalize, formatRelative, statusLabel } from "../../lib/format";
import { useAsync } from "../../lib/useAsync";

const LIMIT = 20;

export function TicketQueuePage() {
  const [params, setParams] = useSearchParams();
  const get = (k: string) => params.get(k) ?? undefined;
  const status = get("status") as TicketStatus | undefined;
  const priority = get("priority") as Priority | undefined;
  const sentiment = get("sentiment") as Sentiment | undefined;
  const category = get("category");
  const q = get("q");
  const review = get("review"); // "pending" | "done" | undefined
  const mine = params.get("mine") === "1";
  const offset = Number(params.get("offset") ?? 0) || 0;

  const [search, setSearch] = useState(q ?? "");
  const info = useAsync(() => api.mlInfo(), []);
  const { data, error, loading, reload } = useAsync(
    (signal) =>
      api.agentTickets(
        {
          status,
          priority,
          sentiment,
          category,
          q,
          needs_review: review === "pending" ? true : review === "done" ? false : undefined,
          assigned_to_me: mine || undefined,
          limit: LIMIT,
          offset,
        },
        signal,
      ),
    [status, priority, sentiment, category, q, review, mine, offset],
  );

  const update = (k: string, v: string | null | undefined) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v);
    else next.delete(k);
    if (k !== "offset") next.delete("offset");
    setParams(next);
  };

  // Debounced search box -> URL
  useEffect(() => {
    const id = window.setTimeout(() => {
      if ((q ?? "") !== search.trim()) update("q", search.trim() || null);
    }, 350);
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  const anyFilter = [status, priority, sentiment, category, q, review].some(Boolean) || mine;
  const categories = info.data?.labels?.category ?? [];

  return (
    <section>
      <div className="page-head">
        <h1>Tickets</h1>
        {data && <span className="muted">{data.total} matching</span>}
      </div>

      {info.data && !info.data.models_loaded && (
        <p className="notice notice-warn small" role="note">
          {info.data.detail} Set category, priority and sentiment manually when triaging.
        </p>
      )}

      <div className="filters" role="search">
        <label className="grow">
          Search
          <input type="search" placeholder="Subject or description" value={search} onChange={(e) => setSearch(e.target.value)} />
        </label>
        <label>
          Status
          <select value={status ?? ""} onChange={(e) => update("status", e.target.value)}>
            <option value="">All</option>
            {TICKET_STATUSES.map((s) => (
              <option key={s} value={s}>
                {statusLabel(s)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Review
          <select value={review ?? ""} onChange={(e) => update("review", e.target.value)}>
            <option value="">All</option>
            <option value="pending">Needs review</option>
            <option value="done">Reviewed</option>
          </select>
        </label>
        <label>
          Final category
          <select value={category ?? ""} onChange={(e) => update("category", e.target.value)}>
            <option value="">All</option>
            {categories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
            {category && !categories.includes(category) && <option value={category}>{category}</option>}
          </select>
        </label>
        <label>
          Final priority
          <select value={priority ?? ""} onChange={(e) => update("priority", e.target.value)}>
            <option value="">All</option>
            {PRIORITIES.map((p) => (
              <option key={p} value={p}>
                {capitalize(p)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Final sentiment
          <select value={sentiment ?? ""} onChange={(e) => update("sentiment", e.target.value)}>
            <option value="">All</option>
            {SENTIMENTS.map((s) => (
              <option key={s} value={s}>
                {capitalize(s)}
              </option>
            ))}
          </select>
        </label>
        <label className="checkbox">
          <input type="checkbox" checked={mine} onChange={(e) => update("mine", e.target.checked ? "1" : null)} />
          Assigned to me
        </label>
        {anyFilter && (
          <button
            type="button"
            className="btn btn-small"
            onClick={() => {
              setSearch("");
              setParams(new URLSearchParams());
            }}
          >
            Clear filters
          </button>
        )}
      </div>
      <p className="muted small">
        Filters on category, priority and sentiment match <strong>final agent decisions</strong>. Unreviewed tickets have no final
        values yet, so use “Needs review” to find them.
      </p>

      {error ? (
        <ErrorBox error={error} onRetry={reload} />
      ) : !data ? (
        <Spinner label="Loading tickets" />
      ) : data.items.length === 0 ? (
        <EmptyState title={anyFilter ? "No tickets match these filters" : "No tickets yet"} />
      ) : (
        <div className={loading ? "refreshing" : undefined}>
          <div className="table-wrap">
            <table className="table queue">
              <thead>
                <tr>
                  <th>Ticket</th>
                  <th>Status</th>
                  <th>Category</th>
                  <th>Priority</th>
                  <th>Review</th>
                  <th>Created</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((t) => {
                  const d = t.prediction_details;
                  return (
                    <tr key={t.id}>
                      <td data-label="Ticket">
                        <Link to={`/agent/tickets/${t.id}`} className="strong">
                          #{t.id} {t.subject}
                        </Link>
                        <div className="muted small">
                          {t.source === "demo" && <DemoBadge />} {t.customer?.full_name ?? "Imported ticket"}
                        </div>
                      </td>
                      <td data-label="Status">
                        <StatusBadge status={t.status} />
                      </td>
                      <td data-label="Category">
                        {t.category ? <span className="final">{t.category}</span> : <SuggestedInline label={t.predicted_category} uncertain={d?.category.uncertain} />}
                      </td>
                      <td data-label="Priority">
                        {t.priority ? (
                          <PriorityText priority={t.priority} />
                        ) : (
                          <SuggestedInline label={t.predicted_priority} uncertain={d?.priority.uncertain} />
                        )}
                      </td>
                      <td data-label="Review">
                        <FinalValue value={t.reviewed_at ? <span className="badge badge-reviewed">Reviewed</span> : null} pending="Needs review" />
                      </td>
                      <td data-label="Created" className="nowrap">
                        {formatRelative(t.created_at)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <Pagination total={data.total} limit={LIMIT} offset={offset} onChange={(o) => update("offset", String(o))} />
        </div>
      )}
    </section>
  );
}
