// Как service worker показывает push: системной карточкой или тостом в открытом кабинете.
// Чистые функции без self, чтобы правила проверялись тестами.

// Тест из «Настройки › Уведомления» проверяет именно системные уведомления устройства, поэтому
// он никогда не уходит в тост. Тег задаёт сервер: push_test_message в notifications/domain/texts.py.
export const SYSTEM_ONLY_TAGS = ["push-test"];

/**
 * Окно, которому отдать push тостом, или null для системной карточки.
 * Только окно в фокусе: просто видимое окно (соседнее, в другом рабочем столе) человек может
 * не смотреть, и тогда уведомление пропало бы.
 */
export function foregroundWindow(windows, payload) {
  if (SYSTEM_ONLY_TAGS.includes(payload.tag)) return null;
  return windows.find((client) => client.focused === true) || null;
}

/**
 * Параметры showNotification. Сервер ставит постоянный тег на вид уведомления (message, order-status …):
 * новое заменяет старое, а не копится. Без renotify замена проходит молча — без баннера и звука,
 * и человеку кажется, что уведомления не приходят.
 */
export function notificationOptions(payload, assets) {
  return {
    body: payload.body,
    icon: assets.icon,
    badge: assets.badge,
    tag: payload.tag || undefined,
    renotify: Boolean(payload.tag),
    data: { url: payload.url, category: payload.category },
  };
}
