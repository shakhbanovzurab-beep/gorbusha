"use client";

import { createPollingResource } from "@/lib/polling-resource";
import { inDomain } from "@/lib/resource-domains";

import { notificationsApi } from "../api/notifications-api";

/** Settings › Notifications, shared by the settings dialog and push sync. */
export const notificationSettingsResource = inDomain("notifications", createPollingResource(notificationsApi.settings));
