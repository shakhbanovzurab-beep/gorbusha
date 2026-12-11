/** Интерфейс экосистемы, в который ведёт роль человека. */
export type PortalRole = "supplier" | "store" | "admin";

export const PORTAL_ROLES: readonly PortalRole[] = ["supplier", "store", "admin"];

/** Главная страница каждого интерфейса: сюда человек попадает после входа. */
export const ROLE_HOME: Record<PortalRole, string> = {
  supplier: "/app/dashboard",
  store: "/store/dashboard",
  admin: "/admin/users",
};

/** Начало адресов интерфейса; чужие адреса роль не открывает. */
export const ROLE_AREA: Record<PortalRole, string> = {
  supplier: "/app",
  store: "/store",
  admin: "/admin",
};

export const ROLE_LABEL: Record<PortalRole, string> = {
  supplier: "Поставщик",
  store: "Магазин",
  admin: "Администратор",
};

export function isPortalRole(value: unknown): value is PortalRole {
  return typeof value === "string" && PORTAL_ROLES.includes(value as PortalRole);
}

/** Роль, которой принадлежит адрес, или null для страниц входа и чужих адресов. */
export function roleAreaOf(path: string): PortalRole | null {
  const pathname = path.split(/[?#]/, 1)[0] ?? "";
  return (
    PORTAL_ROLES.find((role) => {
      const area = ROLE_AREA[role];
      return pathname === area || pathname.startsWith(`${area}/`);
    }) ?? null
  );
}

/** The account header the API sends for the panel: the supplier cabinet, the store, or none for admin. */
export function portalRoleOfPanel(panel: "dashboard" | "store" | "admin"): "supplier" | "store" | null {
  if (panel === "dashboard") return "supplier";
  if (panel === "store") return "store";
  return null;
}

/**
 * Куда вести после входа: `next` — только если его открывает одна из ролей; иначе главная первой роли.
 * Порядок ролей задаёт аккаунт, поэтому человек с двумя интерфейсами попадает в первый по старшинству.
 */
export function portalHomeOf(roles: readonly PortalRole[], next?: string | null): string {
  const primary = roles[0] ?? "supplier";
  if (!next || next.startsWith("//") || next.includes("\\")) return ROLE_HOME[primary];
  const area = roleAreaOf(next);
  return area && roles.includes(area) ? next : ROLE_HOME[primary];
}
