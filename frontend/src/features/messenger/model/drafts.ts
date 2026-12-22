import type { SetMessenger } from "./state";

const PREFIX = "gorbusha.messenger.drafts.v1:";
let accountKey: string | null = null;

function write(drafts: Record<string, string>): void {
  if (accountKey === null) return;
  try {
    if (Object.keys(drafts).length === 0) window.localStorage.removeItem(accountKey);
    else window.localStorage.setItem(accountKey, JSON.stringify(drafts));
  } catch {
    // Хранилище недоступно или полно: черновик живёт, пока открыта вкладка.
  }
}

/** Черновики этого аккаунта с устройства; испорченная запись — пустой список. */
export function readDrafts(accountId: string): Record<string, string> {
  accountKey = PREFIX + accountId;
  try {
    const stored: unknown = JSON.parse(window.localStorage.getItem(accountKey) ?? "{}");
    if (typeof stored !== "object" || stored === null) return {};
    return Object.fromEntries(Object.entries(stored).filter((entry) => typeof entry[1] === "string"));
  } catch {
    return {};
  }
}

export function saveDraft(set: SetMessenger, chatId: string, text: string): void {
  set((state) => {
    if ((state.drafts[chatId] ?? "") === text) return state;
    const { [chatId]: _old, ...rest } = state.drafts;
    const drafts = text.trim() === "" ? rest : { ...rest, [chatId]: text };
    write(drafts);
    return { drafts };
  });
}

/** Выход из аккаунта: черновики всех аккаунтов этого устройства стираются. */
export function clearDrafts(): void {
  try {
    for (const key of Object.keys(window.localStorage)) if (key.startsWith(PREFIX)) window.localStorage.removeItem(key);
  } catch {
    // Хранилище недоступно — стирать нечего.
  }
  accountKey = null;
}
