// Ключи, под которыми разговор раньше лежал в браузере: панель их стирает и больше ничего не пишет.
const OLD_STORAGE_PREFIX = "leo-chat";

/** Стереть разговоры, сохранённые в браузере прежней панелью: разговор теперь живёт только на сервере. */
export function forgetStoredConversations() {
  try {
    const stale = Object.keys(window.localStorage).filter((key) => key.startsWith(OLD_STORAGE_PREFIX));
    for (const key of stale) window.localStorage.removeItem(key);
  } catch {
    // Хранилище недоступно (приватный режим): стирать нечего.
  }
}
