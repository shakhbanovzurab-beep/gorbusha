import { deviceName } from "@/features/identity/domain/device-name";

import { notificationsApi } from "../api/notifications-api";
import type { PushSubscriptionIn, PushSubscriptionView } from "../domain/contract";
import { decodeVapidPublicKey } from "../domain/push";
import { notificationSettingsResource } from "./notification-settings";

export type PushProblemCode = "unsupported" | "denied" | "unavailable" | "failed";

export class PushProblem extends Error {
  readonly code: PushProblemCode;

  constructor(code: PushProblemCode) {
    super(code);
    this.code = code;
  }
}

export function pushSupported(): boolean {
  return (
    typeof window !== "undefined" &&
    window.isSecureContext &&
    "serviceWorker" in navigator &&
    "PushManager" in window &&
    "Notification" in window
  );
}

export function browserPermission(): NotificationPermission | "unsupported" {
  return pushSupported() ? Notification.permission : "unsupported";
}

export async function currentPushSubscription(): Promise<PushSubscription | null> {
  if (!pushSupported()) return null;
  const registration = await navigator.serviceWorker.getRegistration();
  if (!registration || !("pushManager" in registration)) return null;
  return registration.pushManager.getSubscription();
}

function subscriptionBody(subscription: PushSubscription): PushSubscriptionIn {
  const json = subscription.toJSON();
  const p256dh = json.keys?.p256dh;
  const auth = json.keys?.auth;
  if (!json.endpoint || !p256dh || !auth) throw new PushProblem("failed");
  return {
    endpoint: json.endpoint,
    keys: { p256dh, auth },
    device_name: deviceName(navigator.userAgent) ?? "",
  };
}

/** Ask for permission only when the person pressed Enable, subscribe and bind to the account. */
export async function enablePush(vapidPublicKey: string): Promise<PushSubscriptionView> {
  if (!pushSupported()) throw new PushProblem("unsupported");
  if (Notification.permission === "denied") throw new PushProblem("denied");
  if (Notification.permission === "default") {
    const permission = await Notification.requestPermission();
    if (permission !== "granted") throw new PushProblem(permission === "denied" ? "denied" : "failed");
  }
  let registration: ServiceWorkerRegistration;
  try {
    registration = await navigator.serviceWorker.ready;
  } catch {
    throw new PushProblem("unavailable");
  }
  if (!("pushManager" in registration)) throw new PushProblem("unavailable");
  try {
    const existing = await registration.pushManager.getSubscription();
    const subscription =
      existing ??
      (await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: decodeVapidPublicKey(vapidPublicKey),
      }));
    return await notificationsApi.registerSubscription(subscriptionBody(subscription));
  } catch (error) {
    if (error instanceof PushProblem) throw error;
    throw new PushProblem("failed");
  }
}

/** Remove the browser endpoint on this device both locally and on the server. */
export async function disablePush(): Promise<void> {
  const subscription = await currentPushSubscription();
  if (!subscription) return;
  const endpoint = subscription.endpoint;
  try {
    await notificationsApi.unregisterEndpoint({ endpoint });
  } catch {
    // Локальная отписка важнее: серверная строка исчезнет при 404/410 или выходе.
  }
  await subscription.unsubscribe();
}

/** Register an already-issued browser subscription; returns its server row or null. */
export async function registerExistingPush(): Promise<PushSubscriptionView | null> {
  if (!pushSupported() || Notification.permission !== "granted") return null;
  const subscription = await currentPushSubscription();
  if (!subscription) return null;
  try {
    return await notificationsApi.registerSubscription(subscriptionBody(subscription));
  } catch {
    return null;
  }
}

/** Register a subscription object sent by the service worker after pushsubscriptionchange. */
export async function registerChangedPush(body: PushSubscriptionIn): Promise<void> {
  try {
    await notificationsApi.registerSubscription(body);
    await notificationSettingsResource.refreshIfWatched();
  } catch {
    // Следующий вход сверит подписку через registerExistingPush.
  }
}

/** Called before sign-out while the access token is still alive. */
export async function detachPushOnSignOut(): Promise<void> {
  try {
    await disablePush();
  } catch {
    // Сбой уборки не должен мешать выходу из аккаунта.
  }
}
