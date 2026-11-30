/*
 * Client-side changes an agent tool may ask the cabinet to make. The server never sees the
 * widget state or the SQL editor's text; it sends one action, and the page that owns that
 * state listens for it.
 */

export type DashboardWidgetKey =
  | "kpis"
  | "stores"
  | "categories"
  | "products"
  | "spend"
  | "stats"
  | "top_suppliers"
  | "store_categories"
  | "attention"
  | "recent";

export type AgentDashboardAction = {
  readonly action: "show" | "hide" | "toggle" | "only" | "reset";
  readonly widgets: readonly DashboardWidgetKey[];
};

export type AgentSqlResult = {
  readonly columns: readonly string[];
  readonly rows: readonly Readonly<Record<string, unknown>>[];
  readonly error: string | null;
  readonly ms: number;
};

export type AgentSqlAction = {
  readonly action: "set" | "append" | "clear" | "run";
  readonly sql: string;
  readonly result?: AgentSqlResult;
};

export type AgentClientAction = {
  readonly dashboard?: AgentDashboardAction;
  readonly sql?: AgentSqlAction;
};

export const AGENT_CLIENT_ACTION = "gorbusha:agent-client-action";

/** Tell the cabinet what the agent changed; pages that own the state listen and redraw. */
export function dispatchAgentClientAction(action: AgentClientAction) {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent<AgentClientAction>(AGENT_CLIENT_ACTION, { detail: action }));
}

/** Subscribe a page to the agent's client-side changes; returns the unsubscribe. */
export function onAgentClientAction(handler: (action: AgentClientAction) => void) {
  if (typeof window === "undefined") return () => undefined;
  const listener = (event: Event) => handler((event as CustomEvent<AgentClientAction>).detail);
  window.addEventListener(AGENT_CLIENT_ACTION, listener);
  return () => window.removeEventListener(AGENT_CLIENT_ACTION, listener);
}
