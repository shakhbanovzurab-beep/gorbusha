/** The mailbox is one component pair for both panels; the panel it opened in picks the sample letters. */
export const STORE_MAILBOX = typeof window !== "undefined" && window.location.pathname.startsWith("/store");
