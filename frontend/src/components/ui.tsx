import type { ReactNode } from "react";
import type { Priority, TicketStatus } from "../api/types";
import { capitalize, statusLabel } from "../lib/format";

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div className="state state-loading" role="status" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      <span>{label}…</span>
    </div>
  );
}

export function ErrorBox({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <div className="state state-error" role="alert">
      <strong>Something went wrong.</strong> <span>{msg}</span>
      {onRetry && (
        <button type="button" className="btn btn-small" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="state state-empty">
      <strong>{title}</strong>
      {children && <div>{children}</div>}
    </div>
  );
}

export function StatusBadge({ status }: { status: TicketStatus }) {
  return <span className={`badge badge-status-${status}`}>{statusLabel(status)}</span>;
}

/** Marks synthetic records from the demo-data seeder (ticket.source === "demo"). */
export function DemoBadge() {
  return (
    <span className="badge badge-demo" title="Synthetic demo record, not real customer data">
      Demo data
    </span>
  );
}

export function PriorityText({ priority }: { priority: Priority }) {
  return <span className={`prio prio-${priority}`}>{capitalize(priority)}</span>;
}

/** A final (agent-decided) value, or an explicit "not decided" marker when null. */
export function FinalValue({ value, pending = "Not set" }: { value: ReactNode | null; pending?: string }) {
  return value === null || value === undefined || value === "" ? (
    <span className="muted italic">{pending}</span>
  ) : (
    <>{value}</>
  );
}

export function Pagination({
  total,
  limit,
  offset,
  onChange,
}: {
  total: number;
  limit: number;
  offset: number;
  onChange: (offset: number) => void;
}) {
  if (total <= limit) return null;
  const page = Math.floor(offset / limit) + 1;
  const pages = Math.ceil(total / limit);
  return (
    <nav className="pagination" aria-label="Pagination">
      <button type="button" className="btn btn-small" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - limit))}>
        Previous
      </button>
      <span>
        Page {page} of {pages} · {total} tickets
      </span>
      <button type="button" className="btn btn-small" disabled={offset + limit >= total} onClick={() => onChange(offset + limit)}>
        Next
      </button>
    </nav>
  );
}
