/**
 * Действия перед выходом из аккаунта: подписки push, очистка локальных следов.
 * Слайсы регистрируют их здесь, не импортируя друг друга; выход не падает из-за сбоя уборки.
 */
type Cleanup = () => void | Promise<void>;

const handlers = new Set<Cleanup>();

/** Зарегистрировать действие перед выходом; возвращает функцию отмены регистрации. */
export function beforeSignOut(handler: Cleanup): () => void {
  handlers.add(handler);
  return () => {
    handlers.delete(handler);
  };
}

/** Выполнить все действия перед выходом; ошибки не мешают выйти из аккаунта. */
export async function runBeforeSignOut(): Promise<void> {
  await Promise.allSettled([...handlers].map((handler) => Promise.resolve().then(handler)));
}
