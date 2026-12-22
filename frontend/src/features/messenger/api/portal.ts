/** Портал, в котором открыта страница: у человека могут быть оба аккаунта. */
export function portalRole(): "store" | "supplier" {
  return window.location.pathname.startsWith("/store") ? "store" : "supplier";
}

/** Заголовок, по которому сервер выбирает аккаунт запроса. */
export const headers = () => ({ "X-Portal-Role": portalRole() }) as const;
