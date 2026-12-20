"use client";

import { useTranslations } from "use-intl";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";

import { NotificationGroup, NotificationRow } from "./notification-row";
import type { PushBrowserController } from "./use-push-browser";

type NoticeState = "unsupported" | "unconfigured" | "denied";

function StateNotice({ state }: { state: NoticeState }) {
  const t = useTranslations("settingsNotifications");
  if (state === "denied") {
    return (
      <Alert variant="destructive">
        <AlertTitle>{t("states.denied.title")}</AlertTitle>
        <AlertDescription>{t("states.denied.description")}</AlertDescription>
      </Alert>
    );
  }
  if (state === "unconfigured") {
    return (
      <Alert>
        <AlertTitle>{t("states.unconfigured.title")}</AlertTitle>
        <AlertDescription>{t("states.unconfigured.description")}</AlertDescription>
      </Alert>
    );
  }
  return (
    <Alert>
      <AlertTitle>{t("states.unsupported.title")}</AlertTitle>
      <AlertDescription>{t("states.unsupported.description")}</AlertDescription>
    </Alert>
  );
}

function EnableRow({ push }: { push: PushBrowserController }) {
  const t = useTranslations("settingsNotifications");
  return (
    <NotificationRow title={t("states.available.title")} description={t("states.available.description")}>
      <Button size="sm" disabled={push.busy !== null} onClick={push.enable}>
        {push.busy === "enable" ? <Spinner data-icon="inline-start" /> : null}
        {t("states.available.action")}
      </Button>
    </NotificationRow>
  );
}

function SubscribedRow({ push }: { push: PushBrowserController }) {
  const t = useTranslations("settingsNotifications");
  const busy = push.busy !== null;
  return (
    <NotificationRow title={t("states.subscribed.title")} description={t("states.subscribed.description")}>
      <Badge variant="secondary">{t("states.subscribed.badge")}</Badge>
      <Button size="sm" variant="outline" disabled={busy} onClick={push.test}>
        {push.busy === "test" ? <Spinner data-icon="inline-start" /> : null}
        {t("states.subscribed.test")}
      </Button>
      <Button size="sm" variant="ghost" disabled={busy} onClick={push.disable}>
        {push.busy === "disable" ? <Spinner data-icon="inline-start" /> : null}
        {t("states.subscribed.disable")}
      </Button>
    </NotificationRow>
  );
}

function StatusContent({ push }: { push: PushBrowserController }) {
  if (push.checking) {
    return (
      <div className="flex items-center gap-3">
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-8 w-24" />
      </div>
    );
  }
  if (push.state === "available") return <EnableRow push={push} />;
  if (push.state === "subscribed") return <SubscribedRow push={push} />;
  return <StateNotice state={push.state} />;
}

/** The push permission status and its explicit actions. */
export function PushStatusCard({ push }: { push: PushBrowserController }) {
  const t = useTranslations("settingsNotifications");
  return (
    <NotificationGroup title={t("push.title")} description={t("push.description")}>
      <div className="flex flex-col gap-3 py-4">
        <StatusContent push={push} />
        {push.error ? (
          <Alert variant="destructive">
            <AlertTitle>{t("errors.title")}</AlertTitle>
            <AlertDescription>{t(`errors.${push.error}`)}</AlertDescription>
          </Alert>
        ) : null}
      </div>
    </NotificationGroup>
  );
}
