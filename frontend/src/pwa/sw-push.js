// Обработчики Web Push в service worker: фоновая нотификация, фокус при клике,
// переподписка после смены push-подписки браузером.
import { foregroundWindow, notificationOptions } from "./push-display.js";
import { parsePushPayload, safeNotificationPath } from "./safe-links.js";

const ICON = "/app/icon-192.png";
const BADGE = "/app/badge-72.png";

async function notifyForeground(client, payload) {
  // Открытое приложение показывает тост и подтверждает получение; без подтверждения
  // (страница входа, старый клиент) показываем системную карточку, чтобы push не пропал.
  if (typeof MessageChannel !== "function") return false;
  return await new Promise((resolve) => {
    const channel = new MessageChannel();
    const timer = setTimeout(() => resolve(false), 250);
    channel.port1.onmessage = (event) => {
      if (event.data?.type !== "push.foreground.ack") return;
      clearTimeout(timer);
      resolve(true);
    };
    try {
      client.postMessage({ type: "push.foreground", notification: payload }, [channel.port2]);
    } catch {
      clearTimeout(timer);
      resolve(false);
    }
  });
}

async function showPush(event) {
  const payload = parsePushPayload(event.data);
  if (!payload) return;
  const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
  const focused = foregroundWindow(windows, payload);
  if (focused && (await notifyForeground(focused, payload))) return;
  await self.registration.showNotification(payload.title, notificationOptions(payload, { icon: ICON, badge: BADGE }));
}

async function openNotification(event) {
  event.notification.close();
  const url = safeNotificationPath(event.notification.data?.url);
  const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
  const existing = windows.find((client) => {
    try {
      return new URL(client.url).origin === self.location.origin;
    } catch {
      return false;
    }
  });
  if (existing) {
    await existing.focus();
    try {
      await existing.navigate(url);
    } catch {
      existing.postMessage({ type: "push.navigate", url });
    }
    return;
  }
  await self.clients.openWindow(url);
}

async function resubscribe(event) {
  const old = event.oldSubscription;
  if (!old?.options) return;
  try {
    const subscription = await self.registration.pushManager.subscribe(old.options);
    const payload = subscription.toJSON();
    const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    for (const client of windows) {
      client.postMessage({ type: "push.subscriptionChanged", subscription: payload });
    }
  } catch {
    // Браузер не дал переподписаться; приложение сверит подписку при следующем входе.
  }
}

export function installPushHandlers() {
  self.addEventListener("push", (event) => {
    event.waitUntil(showPush(event));
  });
  self.addEventListener("notificationclick", (event) => {
    event.waitUntil(openNotification(event));
  });
  self.addEventListener("pushsubscriptionchange", (event) => {
    event.waitUntil(resubscribe(event));
  });
}
