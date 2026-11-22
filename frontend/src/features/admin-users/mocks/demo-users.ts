import { SUPPLIER_DIRECTORY } from "@/features/store-catalog/data/suppliers";
import { DEMO_STORES } from "@/features/stores/data/demo-stores";

import type { AdminUser, AdminUserCard } from "../domain/contract";

const idOf = (index: number) => `00000000-0000-4000-8000-${String(index + 1).padStart(12, "0")}`;
const loginAt = "2026-11-20T10:00:00Z";

const storeAccounts: AdminUser[] = DEMO_STORES.map((store, index) => ({
  id: idOf(index),
  full_name: store.contact,
  display_name: null,
  email: store.email,
  home: "ru",
  state: store.status === "paused" ? "frozen" : "active",
  created_at: new Date(`${store.registeredAt}T09:00:00Z`).toISOString(),
  last_login_at: store.status === "paused" ? null : loginAt,
  account_kind: "store",
  account_status: "active",
  company: store.name,
  company_id: store.id,
  city: store.city,
  account_detail: `${store.profile} · тариф ${store.plan}`,
}));

const supplierAccounts: AdminUser[] = SUPPLIER_DIRECTORY.map((supplier, index) => ({
  id: idOf(DEMO_STORES.length + index),
  full_name: supplier.contact,
  display_name: null,
  email: supplier.email,
  home: "ru",
  state: "active",
  created_at: new Date(`${supplier.since}T09:00:00Z`).toISOString(),
  last_login_at: loginAt,
  account_kind: "supplier",
  account_status: "active",
  company: supplier.name,
  company_id: supplier.id,
  city: supplier.city,
  account_detail: `${supplier.specialization} · доставка ${supplier.deliveryDays} дн.`,
}));

const people: AdminUser[] = [...storeAccounts, ...supplierAccounts];

/** Search by exact email, or by a part of the person's name, company, or email. Without a query — all accounts. */
export function findUsers(email: string | null, name: string | null): AdminUser[] {
  const text = (email ?? name ?? "").toLocaleLowerCase();
  const found = email
    ? people.filter((person) => person.email.toLocaleLowerCase() === text)
    : people.filter((person) =>
        [person.full_name, person.display_name ?? "", person.company ?? "", person.email]
          .join(" ")
          .toLocaleLowerCase()
          .includes(text),
      );
  return found.toSorted((a, b) => b.created_at.localeCompare(a.created_at));
}

export function cardOf(id: string): AdminUserCard | null {
  const user = people.find((person) => person.id === id);
  if (!user) return null;
  const live = user.state === "active";
  return {
    user,
    work_role: user.account_kind === "store" ? "Владелец магазина" : "Менеджер по продажам",
    country: "RU",
    language: "ru",
    timezone: "Europe/Moscow",
    email_verified_at: user.created_at,
    sessions: live
      ? [
          {
            id: `${id}-s1`,
            client_kind: "web",
            device_label: "Chrome · macOS",
            ip: "203.0.113.7",
            created_at: "2026-11-12T08:00:00Z",
            last_used_at: user.last_login_at ?? user.created_at,
          },
        ]
      : [],
    sign_ins: user.last_login_at
      ? [
          { created_at: user.last_login_at, outcome: "success", client_kind: "web", ip: "203.0.113.7" },
          {
            created_at: "2026-11-09T21:02:00Z",
            outcome: "wrong_password",
            client_kind: "desktop",
            ip: "198.51.100.4",
          },
        ]
      : [],
    spend: live
      ? { today_usd: "0.0412", week_usd: "0.8731", month_usd: "3.1290" }
      : { today_usd: "0", week_usd: "0", month_usd: "0" },
  };
}

/** Blocking and unblocking change the state in the tab's memory. */
export function setState(id: string, state: AdminUser["state"]): void {
  const user = people.find((person) => person.id === id);
  if (user) user.state = state;
}

/** The account's own marketplace status, separate from the person's state. */
export function setAccountStatus(companyId: string, status: NonNullable<AdminUser["account_status"]>): void {
  const user = people.find((person) => person.company_id === companyId);
  if (user) user.account_status = status;
}
