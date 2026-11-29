/** Which set of ready-made questions Leo offers on a page of the user panel, chosen by the page's address. */
export type SuggestionSet =
  | "supplier"
  | "store"
  | "hub"
  | "workspace"
  | "mail"
  | "calendar"
  | "kanban"
  | "meetings"
  | "notes"
  | "fileManager";

const BY_PREFIX: readonly [prefix: string, set: SuggestionSet][] = [
  ["/app/calendar", "calendar"],
  ["/app/kanban", "kanban"],
  ["/app/meetings", "meetings"],
  ["/app/meetings?view=notes", "notes"],
  ["/app/file-manager", "fileManager"],
];

export const suggestionSet = (pathname: string): SuggestionSet => {
  const page = BY_PREFIX.find(([prefix]) => pathname.startsWith(prefix))?.[1];
  if (page) return page;
  return pathname.startsWith("/store") ? "store" : "supplier";
};

/** Each set holds three questions. */
export const SUGGESTION_SLOTS = ["first", "second", "third"] as const;

/** How many business-context variants each role has; every opening takes the next one. */
export const ROLE_VARIANTS = 3;

export type RoleSuggestionSet = "supplier" | "store";

/** The catalog keys of each role's variants, in the order the empty state shows them. */
export const ROLE_SUGGESTION_KEYS = {
  supplier: {
    1: ["supplier.v1.first", "supplier.v1.second", "supplier.v1.third"],
    2: ["supplier.v2.first", "supplier.v2.second", "supplier.v2.third"],
    3: ["supplier.v3.first", "supplier.v3.second", "supplier.v3.third"],
  },
  store: {
    1: ["store.v1.first", "store.v1.second", "store.v1.third"],
    2: ["store.v2.first", "store.v2.second", "store.v2.third"],
    3: ["store.v3.first", "store.v3.second", "store.v3.third"],
  },
} as const;

type VariantStorage = Pick<Storage, "getItem" | "setItem">;

/** The next role variant, kept in the tab's session: two openings never show the same three. */
export function nextRoleVariant(role: RoleSuggestionSet, storage?: VariantStorage): number {
  const target = storage ?? (typeof sessionStorage === "undefined" ? undefined : sessionStorage);
  const key = `leo-role-suggestions:${role}`;
  let current = -1;
  try {
    const raw = target?.getItem(key);
    const saved = raw === null || raw === undefined ? -1 : Number(raw);
    current = Number.isFinite(saved) ? Math.trunc(saved) : -1;
  } catch {
    current = -1;
  }
  const next = (current + 1) % ROLE_VARIANTS;
  try {
    target?.setItem(key, String(next));
  } catch {
    // Private mode and a full storage: the tab simply starts the cycle again.
  }
  return next;
}

export type DayPeriod = "night" | "morning" | "afternoon" | "evening";

/** The part of the day Leo's greeting names, from the viewer's hour (0–23). */
export function dayPeriod(hour: number): DayPeriod {
  if (hour < 5) return "night";
  if (hour < 12) return "morning";
  if (hour < 18) return "afternoon";
  return "evening";
}
