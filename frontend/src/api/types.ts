// Mirrors the backend's OpenAPI schemas (backend/app/schemas.py). Keep in sync when the API changes.

export type Role = "customer" | "agent" | "admin";
export type TicketStatus = "open" | "in_progress" | "resolved" | "closed";
export type Priority = "low" | "medium" | "high";
export type Sentiment = "negative" | "neutral" | "positive";
/** "demo" = synthetic records from the demo-data seeder, never real customer data. */
export type TicketSource = "web" | "dataset_import" | "demo";

export const TICKET_STATUSES: TicketStatus[] = ["open", "in_progress", "resolved", "closed"];
export const PRIORITIES: Priority[] = ["low", "medium", "high"];
export const SENTIMENTS: Sentiment[] = ["negative", "neutral", "positive"];

export interface UserOut {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  created_at: string;
}

export interface UserBrief {
  id: number;
  full_name: string;
  email: string;
}

export interface Token {
  access_token: string;
  token_type: string;
  user: UserOut;
}

export interface LabelScore {
  label: string;
  confidence: number;
}

export interface TermWeight {
  term: string;
  weight: number;
}

export interface TaskPrediction {
  label: string;
  confidence: number;
  threshold: number;
  uncertain: boolean;
  alternatives: LabelScore[];
  top_terms: TermWeight[];
  source: string;
  note: string;
}

export type PredictionTask = "category" | "priority" | "sentiment";

export interface PredictionDetails {
  category: TaskPrediction;
  priority: TaskPrediction;
  sentiment: TaskPrediction;
  source: string;
  suggested_response_source: string;
}

/** Fields every viewer receives. Final values are null until an agent decides them. */
export interface TicketBase {
  id: number;
  subject: string;
  description: string;
  status: TicketStatus;
  source: TicketSource;
  category: string | null;
  priority: Priority | null;
  sentiment: Sentiment | null;
  reviewed_at: string | null;
  resolution: string | null;
  customer: UserBrief | null;
  assigned_agent: UserBrief | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
}

/** Customer pages use this type, so model output cannot be rendered by accident
 *  (the API also nulls those fields for customers). */
export type CustomerTicket = TicketBase;

/** Full TicketOut as returned to agents. */
export interface AgentTicket extends TicketBase {
  prediction_status: "available" | "unavailable" | null;
  predicted_category: string | null;
  category_confidence: number | null;
  predicted_priority: Priority | null;
  priority_confidence: number | null;
  predicted_sentiment: Sentiment | null;
  sentiment_confidence: number | null;
  prediction_details: PredictionDetails | null;
  suggested_response: string | null;
  model_version: string | null;
  predicted_at: string | null;
  reviewed_by: UserBrief | null;
}

export interface TicketList<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface TicketUpdate {
  status?: TicketStatus;
  priority?: Priority;
  category?: string;
  sentiment?: Sentiment;
  accept_predictions?: boolean;
  assigned_agent_id?: number | null;
  resolution?: string | null;
}

export interface TicketFilters {
  status?: TicketStatus;
  priority?: Priority;
  sentiment?: Sentiment;
  category?: string;
  assigned_to_me?: boolean;
  needs_review?: boolean;
  q?: string;
  limit?: number;
  offset?: number;
}

export interface CommentOut {
  id: number;
  body: string;
  is_internal: boolean;
  author: UserBrief | null;
  created_at: string;
}

export interface MlTaskInfo {
  threshold: number;
  held_out_macro_f1: number;
  held_out_accuracy: number;
  evaluated_on: string;
  note: string;
}

export interface MlInfo {
  models_loaded: boolean;
  /** "loaded", or why recommendations are unavailable (e.g. "not_supplied"). */
  status: string;
  /** Human-readable explanation of `status`. */
  detail: string;
  model_version?: string;
  prediction_source?: string;
  labels?: Record<PredictionTask, string[]>;
  tasks?: Record<PredictionTask, MlTaskInfo>;
}

export interface FinalDistribution {
  counts: Record<string, number>;
  not_set: number;
}

export interface RecommendedDistribution {
  counts: Record<string, number>;
  uncertain: number;
}

export interface Agreement {
  compared: number;
  kept: number;
  overridden: number;
}

export interface AgreementByConfidence {
  confident: Agreement;
  uncertain: Agreement;
}

export interface CategoryOverride {
  recommended: string;
  final: string;
  count: number;
}

export interface PriorityResolution {
  resolved_count: number;
  median_hours: number | null;
}

export interface AgeBucket {
  label: string;
  min_hours: number;
  max_hours: number | null;
  count: number;
}

export interface BacklogStats {
  unresolved: number;
  oldest_hours: number | null;
  age_buckets: AgeBucket[];
}

export interface AnalyticsSummary {
  generated_at: string;
  /** Whether synthetic demo tickets are included in every figure. */
  include_demo: boolean;
  /** All tickets by source, regardless of include_demo. */
  by_source: Record<TicketSource, number>;
  total_tickets: number;
  by_status: Record<TicketStatus, number>;
  review: { reviewed: number; not_reviewed: number; with_predictions: number };
  final: Record<PredictionTask, FinalDistribution>;
  recommended: Record<PredictionTask, RecommendedDistribution>;
  agreement: Record<PredictionTask, Agreement>;
  agreement_by_confidence: Record<PredictionTask, AgreementByConfidence>;
  category_overrides: CategoryOverride[];
  resolution: { resolved_count: number; avg_hours: number | null; median_hours: number | null };
  /** Keyed by final priority plus "not_set". */
  resolution_by_priority: Record<Priority | "not_set", PriorityResolution>;
  backlog: BacklogStats;
  created_per_day: { date: string; count: number }[];
  days: number;
}
