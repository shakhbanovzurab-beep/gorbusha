/** One real thing found in the cabinet, not a page of the sidebar. */
export type GlobalSourceId =
  | "notes"
  | "tasks"
  | "files"
  | "mail"
  | "calendar"
  | "messages"
  | "meetings"
  | "products"
  | "inventory"
  | "orders"
  | "sales"
  | "suppliers"
  | "stores"
  | "whiteboards"
  | "support"
  | "users"
  | "complaints"
  | "plans"
  | "models"
  | "dashboard"
  | "livekit";

export type GlobalHit = {
  id: string;
  source: GlobalSourceId;
  title: string;
  subtitle?: string;
  snippet?: string;
  href: string;
  /** A family of near-identical hits (storage/colour variants): the strongest one represents it. */
  family?: string;
  /** When the thing happened or was changed; newer matches rank higher. */
  at?: string;
};

export type GlobalSource = {
  id: GlobalSourceId;
  search: (query: string) => Promise<GlobalHit[]>;
};

export type GlobalGroup = {
  source: GlobalSourceId;
  hits: GlobalHit[];
};

export type GlobalAnswer = {
  groups: GlobalGroup[];
  failed: number;
  total: number;
};
