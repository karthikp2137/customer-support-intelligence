import { useState } from "react";
import { api } from "../../api/endpoints";
import { PRIORITIES, SENTIMENTS, TICKET_STATUSES, type Agreement, type AnalyticsSummary, type PredictionTask } from "../../api/types";
import { BarList, ChartCard, ColumnChart, StatTile, type Datum } from "../../components/charts";
import { EmptyState, ErrorBox, Spinner } from "../../components/ui";
import { capitalize, compact, formatDateTime, formatHours, pct, statusLabel } from "../../lib/format";
import { useAsync } from "../../lib/useAsync";

const RANGES = [7, 30, 90];

const ordered = (counts: Record<string, number>, order?: readonly string[]): Datum[] =>
  order
    ? order.map((k) => ({ label: capitalize(k), value: counts[k] ?? 0 }))
    : Object.entries(counts)
        .map(([label, value]) => ({ label, value }))
        .sort((a, b) => b.value - a.value || a.label.localeCompare(b.label));

export function DashboardPage() {
  const [days, setDays] = useState(30);
  const [includeDemo, setIncludeDemo] = useState(true);
  const { data, error, loading, reload } = useAsync(() => api.analytics(days, includeDemo), [days, includeDemo]);
  const demoCount = data?.by_source.demo ?? 0;

  return (
    <section>
      <div className="page-head">
        <h1>Analytics</h1>
        {data && <span className="muted small">Updated {formatDateTime(data.generated_at)}</span>}
      </div>

      <div className="filters" role="group" aria-label="Volume range">
        <span className="muted small">Ticket volume range:</span>
        {RANGES.map((r) => (
          <button key={r} type="button" className={`chip${r === days ? " chip-on" : ""}`} aria-pressed={r === days} onClick={() => setDays(r)}>
            Last {r} days
          </button>
        ))}
        <span className="muted small">Other figures cover all tickets.</span>
        {demoCount > 0 && (
          <label className="checkbox small">
            <input type="checkbox" checked={includeDemo} onChange={(e) => setIncludeDemo(e.target.checked)} />
            Include synthetic demo data
          </label>
        )}
      </div>

      {data && demoCount > 0 && (
        <p className={`notice small${data.include_demo ? " notice-warn" : ""}`} role="note">
          {data.include_demo ? (
            <>
              <strong>Includes {demoCount} synthetic demo tickets</strong> (of {data.total_tickets}). Their customers,
              conversations, timings and agent decisions were invented by the demo-data seeder; only the model
              recommendations on them are real model output. They are not real customer data.
            </>
          ) : (
            <>Showing non-demo tickets only; {demoCount} synthetic demo tickets are excluded from every figure.</>
          )}
        </p>
      )}

      {error ? (
        <ErrorBox error={error} onRetry={reload} />
      ) : !data ? (
        <Spinner label="Loading analytics" />
      ) : data.total_tickets === 0 ? (
        <EmptyState title="No tickets yet">
          {data.include_demo ? "Charts appear once customers submit tickets." : "There are no tickets apart from demo data."}
        </EmptyState>
      ) : (
        <div className={loading ? "refreshing" : undefined}>
          <Body s={data} />
        </div>
      )}
    </section>
  );
}

function Body({ s }: { s: AnalyticsSummary }) {
  const done = s.by_status.resolved + s.by_status.closed;
  return (
    <div className="stack">
      <div className="tiles">
        <StatTile hero label="Total tickets" value={compact(s.total_tickets)} />
        <StatTile label="Open" value={s.by_status.open} sub={`${s.by_status.in_progress} in progress`} />
        <StatTile label="Resolved or closed" value={done} sub={`${pct(done / s.total_tickets)} of all tickets`} />
        <StatTile label="Needs review" value={s.review.not_reviewed} sub={`${s.review.reviewed} reviewed by agents`} />
        <StatTile
          label="Median time to resolve"
          value={formatHours(s.resolution.median_hours)}
          sub={
            s.resolution.resolved_count
              ? `Average ${formatHours(s.resolution.avg_hours)} · ${s.resolution.resolved_count} resolved`
              : "No resolved tickets yet"
          }
        />
      </div>

      <div className="grid-2">
        <ChartCard title="Tickets by status" data={TICKET_STATUSES.map((k) => ({ label: statusLabel(k), value: s.by_status[k] }))} labelHeader="Status">
          <BarList data={TICKET_STATUSES.map((k) => ({ label: statusLabel(k), value: s.by_status[k] }))} />
        </ChartCard>
        <ChartCard
          title={`Tickets created per day (last ${s.days} days)`}
          data={s.created_per_day.map((d) => ({ label: d.date, value: d.count }))}
          labelHeader="Date"
        >
          <ColumnChart data={s.created_per_day.map((d) => ({ label: d.date, value: d.count }))} />
        </ChartCard>
      </div>

      <div className="grid-2">
        <ChartCard
          title="Unresolved tickets by age"
          subtitle={
            s.backlog.unresolved
              ? `${s.backlog.unresolved} open or in progress · oldest ${formatHours(s.backlog.oldest_hours)}`
              : "Nothing open or in progress"
          }
          data={s.backlog.age_buckets.map((b) => ({ label: b.label, value: b.count }))}
          labelHeader="Age"
        >
          <BarList data={s.backlog.age_buckets.map((b) => ({ label: b.label, value: b.count }))} empty="No unresolved tickets" />
        </ChartCard>
        <ResolutionByPriority s={s} />
      </div>

      <h2 className="section-title">Agent decisions vs model recommendations</h2>
      <p className="muted small section-intro">
        <strong>Final</strong> = values an agent saved. <strong>Recommended</strong> = model output, including tickets nobody has
        reviewed; recommendations are not decisions. The ticket models were trained on synthetic IT/software tickets, so these
        counts describe what the model suggests, not validated e-commerce categories.
      </p>
      <TaskPair s={s} task="category" title="Category" />
      <TaskPair s={s} task="priority" title="Priority" order={PRIORITIES} />
      <TaskPair
        s={s}
        task="sentiment"
        title="Sentiment"
        order={SENTIMENTS}
        warning="Experimental: sentiment recommendations come from a model trained on airline-customer tweets and have not been validated on support tickets."
      />

      <AgreementTable s={s} />
      <OverridesTable s={s} />
    </div>
  );
}

function TaskPair({
  s,
  task,
  title,
  order,
  warning,
}: {
  s: AnalyticsSummary;
  task: PredictionTask;
  title: string;
  order?: readonly string[];
  warning?: string;
}) {
  const final = ordered(s.final[task].counts, order);
  const rec = ordered(s.recommended[task].counts, order);
  const withPred = s.review.with_predictions;
  return (
    <div className="stack-tight">
      {warning && (
        <p className="notice notice-warn small" role="note">
          {warning}
        </p>
      )}
      <div className="grid-2">
        <ChartCard
          title={`${title}: final (agent decisions)`}
          subtitle={`${s.final[task].not_set} of ${s.total_tickets} tickets have no ${title.toLowerCase()} decided yet`}
          data={final}
          labelHeader={title}
        >
          <BarList data={final} empty="No agent decisions yet" />
        </ChartCard>
        <ChartCard
          title={`${title}: recommended (model)`}
          subtitle={
            withPred
              ? `${s.recommended[task].uncertain} of ${withPred} recommendations flagged uncertain`
              : "No tickets have model recommendations"
          }
          data={rec}
          labelHeader={title}
        >
          <BarList data={rec} tone="muted" empty="No recommendations" />
        </ChartCard>
      </div>
    </div>
  );
}

const rate = (a: Agreement) => (a.compared ? `${pct(a.overridden / a.compared)} (${a.overridden}/${a.compared})` : "—");

function ResolutionByPriority({ s }: { s: AnalyticsSummary }) {
  const rows = [...PRIORITIES, "not_set"] as const;
  return (
    <section className="card">
      <h3>Time to resolve by final priority</h3>
      <p className="muted small">Median hours from creation to resolution, grouped by the priority an agent decided.</p>
      <div className="table-wrap">
        <table className="table table-compact">
          <thead>
            <tr>
              <th>Priority</th>
              <th className="num">Resolved</th>
              <th className="num">Median time</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((k) => {
              const r = s.resolution_by_priority[k];
              return (
                <tr key={k}>
                  <td>{k === "not_set" ? "Not decided" : capitalize(k)}</td>
                  <td className="num">{r.resolved_count}</td>
                  <td className="num">{r.resolved_count ? formatHours(r.median_hours) : "—"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function AgreementTable({ s }: { s: AnalyticsSummary }) {
  const tasks: PredictionTask[] = ["category", "priority", "sentiment"];
  const demo = s.include_demo && s.by_source.demo > 0;
  return (
    <section className="card">
      <h3>How often agents kept the recommendation</h3>
      <p className="muted small">
        Counted only on tickets where an agent saved a final value and the model had made a recommendation, split by
        whether the model flagged its recommendation as uncertain. If the flag is useful, flagged recommendations should
        be overridden more often. Small counts make these rates unreliable.
        {demo &&
          " Demo tickets' decisions are the labels their scenarios were written with, so on demo data this compares the model with invented labels, not with real agent behaviour."}
      </p>
      <div className="table-wrap">
        <table className="table table-compact">
          <thead>
            <tr>
              <th>Field</th>
              <th className="num">Compared</th>
              <th className="num">Kept</th>
              <th className="num">Overridden</th>
              <th className="num">Override rate</th>
              <th className="num">When confident</th>
              <th className="num">When flagged uncertain</th>
            </tr>
          </thead>
          <tbody>
            {tasks.map((t) => {
              const a = s.agreement[t];
              const c = s.agreement_by_confidence[t];
              return (
                <tr key={t}>
                  <td>{capitalize(t)}</td>
                  <td className="num">{a.compared}</td>
                  <td className="num">{a.kept}</td>
                  <td className="num">{a.overridden}</td>
                  <td className="num">{a.compared ? pct(a.overridden / a.compared) : "—"}</td>
                  <td className="num">{rate(c.confident)}</td>
                  <td className="num">{rate(c.uncertain)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function OverridesTable({ s }: { s: AnalyticsSummary }) {
  return (
    <section className="card">
      <h3>Most common category corrections</h3>
      <p className="muted small">Where an agent chose a different category from the model's recommendation.</p>
      {s.category_overrides.length === 0 ? (
        <p className="muted small">No category overrides yet.</p>
      ) : (
        <div className="table-wrap">
          <table className="table table-compact">
            <thead>
              <tr>
                <th>Model recommended</th>
                <th>Agent decided</th>
                <th className="num">Tickets</th>
              </tr>
            </thead>
            <tbody>
              {s.category_overrides.map((o) => (
                <tr key={`${o.recommended}→${o.final}`}>
                  <td>{o.recommended}</td>
                  <td>{o.final}</td>
                  <td className="num">{o.count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
