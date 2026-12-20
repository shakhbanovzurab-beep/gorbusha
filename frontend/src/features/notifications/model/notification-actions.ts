"use client";

import { notificationsApi } from "../api/notifications-api";
import type { PushPreferences, PushPreferencesPatch } from "../domain/contract";

/** Save switches and answer the server's whole preferences object. */
export function saveNotificationPreferences(patch: PushPreferencesPatch): Promise<PushPreferences> {
  return notificationsApi.patchPreferences(patch);
}

/** Forget one registered device of the person. */
export function removePushSubscription(subscriptionId: string): Promise<void> {
  return notificationsApi.removeSubscription(subscriptionId);
}

/** Queue one test push for the person's active devices; return how many deliveries were queued. */
export async function sendTestPush(): Promise<number> {
  return (await notificationsApi.sendTest()).queued;
}
