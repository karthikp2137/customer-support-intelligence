import type { TaskPrediction } from "../api/types";
import { capitalize, pct } from "../lib/format";

/** Confidence bar with the validated threshold marked; the number is always printed too. */
export function ConfidenceMeter({ value, threshold }: { value: number; threshold: number }) {
  return (
    <div className="meter" role="img" aria-label={`Model confidence ${pct(value)}, threshold ${pct(threshold)}`}>
      <div className={`meter-fill${value < threshold ? " meter-low" : ""}`} style={{ width: `${Math.min(100, value * 100)}%` }} />
      <div className="meter-threshold" style={{ left: `${threshold * 100}%` }} title={`Threshold ${pct(threshold)}`} />
    </div>
  );
}

export function UncertainBadge({ uncertain }: { uncertain: boolean }) {
  return uncertain ? (
    <span className="badge badge-uncertain" title="Confidence is below the threshold selected on validation data">
      ⚠ Uncertain
    </span>
  ) : (
    <span className="badge badge-confident" title="Confidence is at or above the validated threshold">
      ✓ Above threshold
    </span>
  );
}

/** Small inline hint for lists: "suggested: X (uncertain)". Agent views only. */
export function SuggestedInline({ label, uncertain }: { label: string | null; uncertain?: boolean }) {
  if (!label) return <span className="muted small">no suggestion</span>;
  return (
    <span className="suggested">
      <span className="suggested-tag">suggested</span> {capitalize(label)}
      {uncertain && (
        <span className="uncertain-mark" title="Uncertain recommendation" aria-label="uncertain">
          {" "}
          ⚠
        </span>
      )}
    </span>
  );
}

export function RecommendationDetail({ p }: { p: TaskPrediction }) {
  return (
    <div className="rec">
      <div className="rec-head">
        <span className="rec-label">{capitalize(p.label)}</span>
        <UncertainBadge uncertain={p.uncertain} />
      </div>
      <ConfidenceMeter value={p.confidence} threshold={p.threshold} />
      <p className="muted small">
        Model confidence {pct(p.confidence)} · threshold {pct(p.threshold)}. Confidence is an uncalibrated model score,
        not a probability of being correct.
      </p>
      {p.alternatives.length > 1 && (
        <p className="small">
          <span className="muted">Next most likely: </span>
          {p.alternatives
            .slice(1)
            .map((a) => `${capitalize(a.label)} (${pct(a.confidence)})`)
            .join(", ")}
        </p>
      )}
      {p.top_terms.length > 0 && (
        <p className="small">
          <span className="muted">Words that pushed toward this label: </span>
          {p.top_terms.map((t) => (
            <code key={t.term} className="term">
              {t.term}
            </code>
          ))}
        </p>
      )}
    </div>
  );
}
