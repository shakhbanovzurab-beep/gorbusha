"use client";

import { useEffect, useState } from "react";

import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { apiErrorDescription } from "@/lib/api/error-description";

import type { PushSettings, PushSubscriptionView } from "../domain/contract";
import { type PushBrowserState, pushStateOf } from "../domain/push";
import { removePushSubscription, sendTestPush } from "../model/notification-actions";
import { notificationSettingsResource } from "../model/notification-settings";
import {
  browserPermission,
  currentPushSubscription,
  disablePush,
  enablePush,
  PushProblem,
  type PushProblemCode,
  pushSupported,
  registerExistingPush,
} from "../model/push-subscription";

function mergeSubscription(view: PushSubscriptionView): void {
  notificationSettingsResource.update((data) => {
    const exists = data.subscriptions.some((item) => item.id === view.id);
    const subscriptions = exists
      ? data.subscriptions.map((item) => (item.id === view.id ? view : item))
      : [...data.subscriptions, view];
    return { ...data, subscriptions };
  });
}

function dropSubscription(subscriptionId: string): void {
  notificationSettingsResource.update((data) => ({
    ...data,
    subscriptions: data.subscriptions.filter((item) => item.id !== subscriptionId),
  }));
}

function problemOf(error: unknown): PushProblemCode {
  if (error instanceof PushProblem) return error.code;
  return "failed";
}

export interface PushBrowserController {
  state: PushBrowserState;
  checking: boolean;
  busy: string | null;
  error: PushProblemCode | null;
  currentId: string | null;
  enable: () => void;
  disable: () => void;
  test: () => void;
  remove: (id: string) => void;
}

/** Browser state and actions of the push section; permission is requested only inside enable(). */
export function usePushBrowser(settings: PushSettings): PushBrowserController {
  const t = useTranslations("settingsNotifications");
  const words = useTranslations("settings");
  const [supported, setSupported] = useState(pushSupported);
  const [permission, setPermission] = useState<NotificationPermission | "unsupported">(browserPermission);
  const [subscribed, setSubscribed] = useState(false);
  const [checking, setChecking] = useState(pushSupported);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<PushProblemCode | null>(null);
  const [currentId, setCurrentId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function inspect() {
      if (!pushSupported()) {
        setSupported(false);
        setPermission("unsupported");
        setChecking(false);
        return;
      }
      setPermission(Notification.permission);
      const current = await currentPushSubscription().catch(() => null);
      if (!active) return;
      setSubscribed(current !== null);
      if (current !== null && Notification.permission === "granted") {
        const view = await registerExistingPush();
        if (!active) return;
        if (view !== null) {
          setCurrentId(view.id);
          mergeSubscription(view);
        }
      }
      if (active) setChecking(false);
    }
    void inspect();
    return () => {
      active = false;
    };
  }, []);

  const state = pushStateOf({
    supported,
    permission,
    subscribed,
    serverEnabled: settings.push_enabled,
    publicKey: settings.vapid_public_key,
  });

  const enable = () => {
    const key = settings.vapid_public_key;
    if (!key) {
      setError("unavailable");
      return;
    }
    setBusy("enable");
    setError(null);
    void enablePush(key)
      .then((view) => {
        setPermission(browserPermission());
        setSubscribed(true);
        setCurrentId(view.id);
        mergeSubscription(view);
        toast.success(t("status.enabled"));
      })
      .catch((cause: unknown) => {
        setPermission(browserPermission());
        setError(problemOf(cause));
      })
      .finally(() => setBusy(null));
  };

  const disable = () => {
    setBusy("disable");
    setError(null);
    void disablePush()
      .then(() => {
        setSubscribed(false);
        setCurrentId(null);
        if (currentId === null) void notificationSettingsResource.reload();
        else dropSubscription(currentId);
        toast.success(t("status.disabled"));
      })
      .catch((cause: unknown) => {
        setError(problemOf(cause));
        toast.error(words("saveFailed"), { description: apiErrorDescription(cause) });
      })
      .finally(() => setBusy(null));
  };

  const test = () => {
    setBusy("test");
    setError(null);
    void sendTestPush()
      .then((queued) => {
        if (queued > 0) toast.success(t("status.testSent"));
        else toast.info(t("status.testNone"));
      })
      .catch((cause: unknown) => {
        setError(problemOf(cause));
        toast.error(t("status.testFailed"), { description: apiErrorDescription(cause) });
      })
      .finally(() => setBusy(null));
  };

  const remove = (id: string) => {
    setBusy(id);
    setError(null);
    const action =
      id === currentId
        ? disablePush().then(() => {
            setSubscribed(false);
            setCurrentId(null);
          })
        : removePushSubscription(id);
    void action
      .then(() => {
        dropSubscription(id);
        toast.success(t("devices.removed"));
      })
      .catch((cause: unknown) => {
        setError(problemOf(cause));
        toast.error(words("saveFailed"), { description: apiErrorDescription(cause) });
      })
      .finally(() => setBusy(null));
  };

  return { state, checking, busy, error, currentId, enable, disable, test, remove };
}
