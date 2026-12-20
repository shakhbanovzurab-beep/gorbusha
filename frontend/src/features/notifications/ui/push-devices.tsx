"use client";

import { Bell } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { Spinner } from "@/components/ui/spinner";

import type { PushSubscriptionView } from "../domain/contract";
import { NotificationGroup } from "./notification-row";

function DeviceRow({
  device,
  current,
  busy,
  onRemove,
}: {
  device: PushSubscriptionView;
  current: boolean;
  busy: boolean;
  onRemove: () => void;
}) {
  const t = useTranslations("settingsNotifications");
  const format = useFormatter();
  const last = device.last_success_at ?? device.created_at;

  return (
    <li className="flex flex-wrap items-center gap-3 py-3">
      <Bell className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
      <div className="flex min-w-0 flex-1 flex-col">
        <span className="flex flex-wrap items-center gap-2 font-medium text-sm">
          <span dir="auto" className="truncate">
            {device.device_name || t("devices.unknown")}
          </span>
          {current ? <Badge variant="secondary">{t("devices.thisDevice")}</Badge> : null}
        </span>
        <span className="text-muted-foreground text-xs">
          {device.last_success_at
            ? t("devices.lastNotified", { time: format.relativeTime(new Date(last)) })
            : t("devices.connected", { time: format.relativeTime(new Date(last)) })}
        </span>
      </div>
      <Button variant="outline" size="sm" disabled={busy} onClick={onRemove}>
        {busy ? <Spinner data-icon="inline-start" /> : null}
        {t("devices.remove")}
      </Button>
    </li>
  );
}

/** Devices that currently receive push notifications for this person. */
export function PushDevices({
  devices,
  currentId,
  busyId,
  onRemove,
}: {
  devices: PushSubscriptionView[];
  currentId: string | null;
  busyId: string | null;
  onRemove: (id: string) => void;
}) {
  const t = useTranslations("settingsNotifications");
  return (
    <NotificationGroup title={t("devices.title")} description={t("devices.description")}>
      {devices.length === 0 ? (
        <Empty className="my-4 p-4">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <Bell />
            </EmptyMedia>
            <EmptyTitle>{t("devices.emptyTitle")}</EmptyTitle>
            <EmptyDescription>{t("devices.emptyDescription")}</EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : (
        <ul className="divide-y">
          {devices.map((device) => (
            <DeviceRow
              key={device.id}
              device={device}
              current={device.id === currentId}
              busy={busyId !== null}
              onRemove={() => onRemove(device.id)}
            />
          ))}
        </ul>
      )}
    </NotificationGroup>
  );
}
