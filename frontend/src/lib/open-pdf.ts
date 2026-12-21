/** Ссылка на документ, которую можно открыть и переслать до `expires_at`; `short_url` — её форма clck.ru. */
export type SharedDocumentLink = { url: string; expires_at: string; short_url?: string | null };

/** Короткую ссылку просят только для копирования: открытие не ждёт clck.ru. */
export type DocumentLinkRequest = { short: boolean };

/** Текст для буфера: короткая ссылка clck.ru, а если сокращатель не ответил — полная. */
export function linkToShare(load: (request: DocumentLinkRequest) => Promise<SharedDocumentLink>): Promise<string> {
  return load({ short: true }).then((link) => link.short_url ?? link.url);
}

/**
 * Открывает документ по его постоянной ссылке в новой вкладке. Вкладка открывается сразу, в жесте
 * пользователя, а адрес ставится, когда сервер выдал ссылку: иначе браузер заблокирует всплывающее окно.
 */
export async function openLinkInNewTab(load: () => Promise<SharedDocumentLink>): Promise<void> {
  const tab = window.open("", "_blank");
  if (!tab) throw new Error("popup_blocked");
  tab.opener = null;
  try {
    const link = await load();
    tab.location.replace(link.url);
  } catch (error) {
    tab.close();
    throw error;
  }
}
