import type { AccountAction, AdminUser } from "./contract";

/**
 * Какое действие с аккаунтом доступно администратору: принять оплату, заблокировать или вернуть. Человек без
 * аккаунта, с баном или в удалении не получает ни одного.
 */
export function accountActionOf(user: AdminUser): AccountAction | null {
  if (user.company_id === undefined || user.state !== "active") return null;
  if (user.account_status === "pending") return "confirmPayment";
  if (user.account_status === "active") return "block";
  if (user.account_status === "frozen") return "unblock";
  return null;
}
