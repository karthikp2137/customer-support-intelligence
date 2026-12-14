// One function per existing backend route (see backend OpenAPI at /docs).
import { request } from "./client";
import type {
  AgentTicket,
  AnalyticsSummary,
  CommentOut,
  CustomerTicket,
  MlInfo,
  TicketFilters,
  TicketList,
  TicketUpdate,
  Token,
  UserOut,
} from "./types";

export const api = {
  login: (email: string, password: string) =>
    request<Token>("/auth/login", { method: "POST", form: { username: email, password } }),
  register: (body: { email: string; password: string; full_name: string }) =>
    request<UserOut>("/auth/register", { method: "POST", json: body }),
  me: () => request<UserOut>("/auth/me"),
  agents: () => request<UserOut[]>("/users/agents"),

  // Customer- and agent-facing calls share routes; the server scopes and redacts by role.
  createTicket: (body: { subject: string; description: string }) =>
    request<CustomerTicket>("/tickets", { method: "POST", json: body }),
  myTickets: (f: TicketFilters, signal?: AbortSignal) =>
    request<TicketList<CustomerTicket>>("/tickets", { query: { ...f }, signal }),
  customerTicket: (id: number) => request<CustomerTicket>(`/tickets/${id}`),

  agentTickets: (f: TicketFilters, signal?: AbortSignal) =>
    request<TicketList<AgentTicket>>("/tickets", { query: { ...f }, signal }),
  agentTicket: (id: number) => request<AgentTicket>(`/tickets/${id}`),
  updateTicket: (id: number, body: TicketUpdate) =>
    request<AgentTicket>(`/tickets/${id}`, { method: "PATCH", json: body }),
  repredict: (id: number) => request<AgentTicket>(`/tickets/${id}/repredict`, { method: "POST" }),

  comments: (id: number) => request<CommentOut[]>(`/tickets/${id}/comments`),
  addComment: (id: number, body: string, isInternal = false) =>
    request<CommentOut>(`/tickets/${id}/comments`, { method: "POST", json: { body, is_internal: isInternal } }),

  mlInfo: () => request<MlInfo>("/ml/info"),
  analytics: (days: number, includeDemo = true) =>
    request<AnalyticsSummary>("/analytics/summary", { query: { days, include_demo: includeDemo } }),
};
