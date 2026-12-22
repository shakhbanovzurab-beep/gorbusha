// Обработчики Web Push в service worker: карточки уведомлений и звонков, фокус при клике,
// переподписка после смены push-подписки браузером.
import { callOptions, callPath, DECLINE } from "./call-display.js";
import { foregroundWindow, notificationOptions } from "./push-display.js";
import { parsePushPayload, safeNotificationPath } from "./safe-links.js";

const ICON = "/app/icon-192.png";
const BADGE = "/app/badge-72.png";
const FOREGROUND_MS = 250;
// Свёрнутое окно просыпается не сразу.
const WAKE_MS = 1_000;

const windowsOfApp = async () => {
  const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
  return windows.filter((client) => client.url.startsWith(`${self.location.origin}/`));
};

/** Спросить окно и дождаться его ответа; false — окно не взялось: страница входа, старый клиент, спит. */
function ask(client, message, wait) {
  if (typeof MessageChannel !== "function") return Promise.resolve(false);
  return new Promise((resolve) => {
    const channel = new MessageChannel();
    const timer = setTimeout(() => resolve(false), wait);
    channel.port1.onmessage = (event) => {
      if (event.data?.type !== `${message.type}.ack`) return;
      clearTimeout(timer);
      resolve(true);
    };
    try {
      client.postMessage(message, [channel.port2]);
    } catch {
      clearTimeout(timer);
      resolve(false);
    }
  });
}

async function closeCard(tag) {
  const cards = await self.registration.getNotifications({ tag });
  for (const card of cards) card.close();
}

async function showPush(event) {
  const payload = parsePushPayload(event.data);
  if (!payload) return;
  const base = notificationOptions(payload, { icon: ICON, badge: BADGE });
  const over = payload.call?.phase === "over";
  // Открытый кабинет показывает тост, а о звонке звонит сам; без его ответа показываем системную карточку.
  const focused = over ? null : foregroundWindow(await windowsOfApp(), payload);
  if (focused && (await ask(focused, { type: "push.foreground", notification: payload }, FOREGROUND_MS))) return;
  const options = payload.call
    ? callOptions(payload, base, { now: Date.now(), language: self.navigator.language })
    : base;
  await self.registration.showNotification(payload.title, options);
  // Браузер требует карточку на каждый push, поэтому снятый звонок заменяется тихой и сразу закрывается.
  if (over) await closeCard(payload.tag);
}

async function openPath(url) {
  const [existing] = await windowsOfApp();
  if (!existing) {
    await self.clients.openWindow(url);
    return;
  }
  await existing.focus();
  // Кабинет переходит сам: перезагрузка страницы оборвала бы идущий разговор.
  if (await ask(existing, { type: "push.navigate", url }, WAKE_MS)) return;
  try {
    await existing.navigate(url);
  } catch {
    await self.clients.openWindow(url);
  }
}

async function clicked(event) {
  const { data, close } = event.notification;
  close.call(event.notification);
  if (event.action === DECLINE && data?.call) {
    // Токен доступа живёт в памяти окна, поэтому отклоняет кабинет; закрытый — откроется и отклонит.
    const asked = (await windowsOfApp()).map((client) =>
      ask(client, { type: "call.decline", id: data.call.id }, WAKE_MS),
    );
    if ((await Promise.all(asked)).includes(true)) return;
  }
  await openPath(safeNotificationPath(callPath(data?.url ?? "", data, event.action)));
}

async function resubscribe(event) {
  const old = event.oldSubscription;
  if (!old?.options) return;
  try {
    const subscription = await self.registration.pushManager.subscribe(old.options);
    const payload = subscription.toJSON();
    for (const client of await windowsOfApp()) {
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
    event.waitUntil(clicked(event));
  });
  self.addEventListener("pushsubscriptionchange", (event) => {
    event.waitUntil(resubscribe(event));
  });
}
