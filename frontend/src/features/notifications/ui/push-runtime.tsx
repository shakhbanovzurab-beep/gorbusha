"use client";

import { useEffect } from "react";

import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { deviceName } from "@/features/identity/domain/device-name";
import { useSession } from "@/features/identity/model/session-store";
import { beforeSignOut } from "@/lib/before-sign-out";
import { useRouter } from "@/lib/navigation";

import { isSafeNotificationPath } from "../domain/push";
import { detachPushOnSignOut, registerChangedPush, registerExistingPush } from "../model/push-subscription";

interface PushMessage {
  type?: string;
  notification?: { title?: string; body?: string; url?: string; call?: { phase?: string } | null };
  url?: string;
  subscription?: { endpoint?: string; keys?: { p256dh?: string; auth?: string } };
}

/** Foreground push toasts, subscription resync and the sign-out cleanup of this browser. */
export function PushRuntime() {
  const t = useTranslations("settingsNotifications");
  const router = useRouter();
  const session = useSession();

  useEffect(() => beforeSignOut(detachPushOnSignOut), []);

  useEffect(() => {
    if (session.status === "signed-in") void registerExistingPush();
  }, [session.status]);

  useEffect(() => {
    if (!("serviceWorker" in navigator)) return;
    const onMessage = (event: MessageEvent) => {
      const data = event.data as PushMessage | null;
      if (!data || typeof data !== "object") return;
      if (data.type === "push.foreground" && data.notification) {
        // На входящий отвечает сама связь (features/messenger): она знает, может ли кабинет зазвонить.
        if (data.notification.call?.phase === "ringing") return;
        const title = data.notification.title ?? "Gorbusha";
        const body = data.notification.body ?? "";
        const url = data.notification.url ?? "";
        if (!isSafeNotificationPath(url)) return;
        event.ports[0]?.postMessage({ type: "push.foreground.ack" });
        // Эта переписка уже на экране.
        if (url === window.location.pathname + window.location.search) return;
        toast(title, {
          description: body || undefined,
          action: { label: t("push.open"), onClick: () => router.push(url) },
        });
      } else if (data.type === "push.navigate" && typeof data.url === "string") {
        if (!isSafeNotificationPath(data.url)) return;
        event.ports[0]?.postMessage({ type: "push.navigate.ack" });
        router.push(data.url);
      } else if (data.type === "push.subscriptionChanged" && data.subscription) {
        const { endpoint, keys } = data.subscription;
        if (!endpoint || !keys?.p256dh || !keys.auth) return;
        void registerChangedPush({
          endpoint,
          keys: { p256dh: keys.p256dh, auth: keys.auth },
          device_name: deviceName(navigator.userAgent) ?? "",
        });
      }
    };
    navigator.serviceWorker.addEventListener("message", onMessage);
    return () => navigator.serviceWorker.removeEventListener("message", onMessage);
  }, [router, t]);

  return null;
}
