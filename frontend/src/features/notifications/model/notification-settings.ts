"use client";

import { createPollingResource } from "@/lib/polling-resource";

import { notificationsApi } from "../api/notifications-api";

/** Settings › Notifications, shared by the settings dialog and push sync. */
export const notificationSettingsResource = createPollingResource(notificationsApi.settings);
