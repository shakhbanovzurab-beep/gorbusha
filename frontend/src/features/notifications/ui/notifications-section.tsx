"use client";

import { useTranslations } from "use-intl";

import { LoadError } from "@/components/feedback";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { usePollingResource } from "@/hooks/use-polling-resource";

import type { PushSettings } from "../domain/contract";
import { notificationSettingsResource } from "../model/notification-settings";
import { NotificationTypes } from "./notification-types";
import { PushDevices } from "./push-devices";
import { PushStatusCard } from "./push-status-card";
import { usePushBrowser } from "./use-push-browser";

function NotificationsContent({ settings }: { settings: PushSettings }) {
  const push = usePushBrowser(settings);
  return (
    <div className="flex flex-col gap-6">
      <PushStatusCard push={push} />
      <Separator />
      <NotificationTypes preferences={settings.preferences} />
      <Separator />
      <PushDevices
        devices={settings.subscriptions}
        currentId={push.currentId}
        busyId={push.busy}
        onRemove={push.remove}
      />
    </div>
  );
}

/** Settings › Notifications: permission status, kinds of push and registered devices. */
export function NotificationsSection() {
  const t = useTranslations("settings");
  const state = usePollingResource(notificationSettingsResource);
  if (state.status === "loading") return <Skeleton className="h-64 rounded-xl" />;
  if (state.status === "error") {
    return (
      <LoadError
        title={t("loadFailed")}
        message={state.message}
        onRetry={() => void notificationSettingsResource.refresh()}
      />
    );
  }
  return <NotificationsContent settings={state.data} />;
}
