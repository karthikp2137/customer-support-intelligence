import { useState, type ReactNode } from "react";
import { compact } from "../lib/format";

export interface Datum {
  label: string;
  value: number;
}

/** Stat tile: label · value · optional sub-line. */
export function StatTile({ label, value, sub, hero }: { label: string; value: ReactNode; sub?: ReactNode; hero?: boolean }) {
  return (
    <div className={`tile${hero ? " tile-hero" : ""}`}>
      <div className="tile-label">{label}</div>
      <div className="tile-value">{value}</div>
      {sub && <div className="tile-sub">{sub}</div>}
    </div>
  );
}

function TableView({ data, unit, labelHeader }: { data: Datum[]; unit: string; labelHeader: string }) {
  const total = data.reduce((s, d) => s + d.value, 0);
  return (
    <table className="table table-compact">
      <thead>
        <tr>
          <th>{labelHeader}</th>
          <th className="num">{unit}</th>
          <th className="num">Share</th>
        </tr>
      </thead>
      <tbody>
        {data.map((d) => (
          <tr key={d.label}>
            <td>{d.label}</td>
            <td className="num">{d.value}</td>
            <td className="num">{total ? `${Math.round((d.value / total) * 100)}%` : "—"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Chart card with a chart/table toggle (every chart has a table twin). */
export function ChartCard({
  title,
  subtitle,
  data,
  unit = "Tickets",
  labelHeader = "Label",
  children,
  footer,
}: {
  title: string;
  subtitle?: ReactNode;
  data: Datum[];
  unit?: string;
  labelHeader?: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  const [table, setTable] = useState(false);
  return (
    <section className="card chart-card">
      <div className="card-head">
        <div>
          <h3>{title}</h3>
          {subtitle && <p className="muted small">{subtitle}</p>}
        </div>
        <button type="button" className="link-button small" onClick={() => setTable(!table)} aria-pressed={table}>
          {table ? "Show chart" : "Show table"}
        </button>
      </div>
      {table ? <TableView data={data} unit={unit} labelHeader={labelHeader} /> : children}
      {footer && <div className="chart-footer">{footer}</div>}
    </section>
  );
}

/** Horizontal bars, single series. Value printed at each bar's tip; hover/focus shows a tooltip. */
export function BarList({ data, tone = "primary", empty = "No data yet" }: { data: Datum[]; tone?: "primary" | "muted"; empty?: string }) {
  const max = Math.max(0, ...data.map((d) => d.value));
  const total = data.reduce((s, d) => s + d.value, 0);
  if (data.length === 0 || total === 0) return <p className="muted small chart-empty">{empty}</p>;
  return (
    <ul className={`bars bars-${tone}`}>
      {data.map((d) => {
        const share = total ? Math.round((d.value / total) * 100) : 0;
        const tip = `${d.label}: ${d.value} (${share}%)`;
        return (
          <li key={d.label} className="bar-row" tabIndex={0} aria-label={tip} data-tip={tip}>
            <span className="bar-label" title={d.label}>
              {d.label}
            </span>
            <span className="bar-track">
              {d.value > 0 && <span className="bar" style={{ width: `${(d.value / max) * 100}%` }} />}
              <span className="bar-value">{compact(d.value)}</span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** Daily columns over a date range, single series, with y-axis ticks and per-column tooltips. */
export function ColumnChart({ data }: { data: Datum[] }) {
  const max = Math.max(0, ...data.map((d) => d.value));
  if (max === 0) return <p className="muted small chart-empty">No tickets created in this period.</p>;
  const step = niceStep(max);
  const top = Math.ceil(max / step) * step;
  const ticks = Array.from({ length: top / step + 1 }, (_, i) => i * step);
  const labelEvery = Math.ceil(data.length / 8);
  return (
    <div className="columns-chart">
      <div className="y-axis" aria-hidden="true">
        {ticks.map((t) => (
          <span key={t} style={{ bottom: `${(t / top) * 100}%` }}>
            {compact(t)}
          </span>
        ))}
      </div>
      <div className="plot">
        {ticks.map((t) => (
          <span key={t} className="gridline" style={{ bottom: `${(t / top) * 100}%` }} />
        ))}
        <ol className="columns">
          {data.map((d) => {
            const tip = `${d.label}: ${d.value} ticket${d.value === 1 ? "" : "s"}`;
            return (
              <li key={d.label} className="col" tabIndex={0} aria-label={tip} data-tip={tip}>
                {d.value > 0 && <span className="col-bar" style={{ height: `${(d.value / top) * 100}%` }} />}
              </li>
            );
          })}
        </ol>
        <ol className="x-axis" aria-hidden="true">
          {data.map((d, i) => (
            <li key={d.label}>{i % labelEvery === 0 ? shortDate(d.label) : ""}</li>
          ))}
        </ol>
      </div>
    </div>
  );
}

function niceStep(max: number): number {
  const raw = max / 4;
  const pow = 10 ** Math.floor(Math.log10(Math.max(1, raw)));
  for (const m of [1, 2, 5, 10]) if (m * pow >= raw) return Math.max(1, m * pow);
  return Math.max(1, 10 * pow);
}

function shortDate(iso: string): string {
  const d = new Date(`${iso}T00:00:00`);
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
