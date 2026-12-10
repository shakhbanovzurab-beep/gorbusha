import type { PortalRole } from "./portal-role";

/**
 * Учётные записи примерного API: публичной регистрации нет, поэтому войти можно только ими. Показываются на
 * экране входа только в режиме разработки; в production-сборку не попадают вместе с моками.
 */
export interface DemoLogin {
  email: string;
  password: string;
  name: string;
  roles: PortalRole[];
}

export const DEMO_LOGINS: readonly DemoLogin[] = [
  {
    email: "supplier@gorbusha.tech",
    password: "Supplier#2026",
    name: "Анна Поставщикова",
    roles: ["supplier"],
  },
  {
    email: "store@gorbusha.tech",
    password: "Store#2026",
    name: "Магомед Магазинов",
    roles: ["store"],
  },
  {
    email: "admin@gorbusha.tech",
    password: "Admin#2026",
    name: "Администратор платформы",
    roles: ["admin"],
  },
  {
    email: "multi@gorbusha.tech",
    password: "Multi#2026",
    name: "Ирина Обазова",
    roles: ["supplier", "store"],
  },
];
