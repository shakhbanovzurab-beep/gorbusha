import { type PortalRole, roleAreaOf } from "@/features/identity/domain/portal-role";

const HOME: Record<PortalRole, string> = {
  supplier: "/app/dashboard",
  store: "/store/dashboard",
  admin: "/admin/dashboard",
};

/** The home of the panel the broken address belongs to; the site root outside every panel. */
export function notFoundHome(pathname: string): string {
  const area = roleAreaOf(pathname);
  return area === null ? "/" : HOME[area];
}
