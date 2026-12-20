"use client";

import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Switch } from "@/components/ui/switch";
import { apiErrorDescription } from "@/lib/api/error-description";

import type { NotificationCategory, PushPreferences } from "../domain/contract";
import { NOTIFICATION_CATEGORIES } from "../domain/push";
import { saveNotificationPreferences } from "../model/notification-actions";
import { notificationSettingsResource } from "../model/notification-settings";
import { NotificationGroup, NotificationRow } from "./notification-row";

/** Per-kind notification switches, saved as soon as they are flipped. */
export function NotificationTypes({ preferences }: { preferences: PushPreferences }) {
  const t = useTranslations("settingsNotifications");
  const words = useTranslations("settings");

  const save = (category: NotificationCategory, value: boolean) => {
    const before = notificationSettingsResource.getSnapshot();
    notificationSettingsResource.update((data) => ({
      ...data,
      preferences: { ...data.preferences, [category]: value },
    }));
    void saveNotificationPreferences({ [category]: value })
      .then((saved) => {
        notificationSettingsResource.update((data) =>
          data.preferences[category] === value
            ? { ...data, preferences: { ...data.preferences, [category]: saved[category] } }
            : data,
        );
      })
      .catch((error: unknown) => {
        if (before.status === "ready") {
          const previous = before.data.preferences[category];
          notificationSettingsResource.update((data) =>
            data.preferences[category] === value
              ? { ...data, preferences: { ...data.preferences, [category]: previous } }
              : data,
          );
        }
        toast.error(words("saveFailed"), { description: apiErrorDescription(error) });
      });
  };

  return (
    <NotificationGroup title={t("types.title")} description={t("types.description")}>
      {NOTIFICATION_CATEGORIES.map((category) => (
        <NotificationRow
          key={category}
          title={t(`types.${category}.title`)}
          description={t(`types.${category}.description`)}
          htmlFor={`notification-${category}`}
        >
          <Switch
            id={`notification-${category}`}
            checked={preferences[category]}
            onCheckedChange={(checked) => save(category, checked)}
          />
        </NotificationRow>
      ))}
    </NotificationGroup>
  );
}
