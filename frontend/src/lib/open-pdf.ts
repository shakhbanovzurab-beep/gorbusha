/** Ссылка на документ, которую можно открыть и переслать до `expires_at`. */
export type SharedDocumentLink = { url: string; expires_at: string };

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
