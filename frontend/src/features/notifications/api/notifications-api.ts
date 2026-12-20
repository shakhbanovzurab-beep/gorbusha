import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type {
  PushPreferences,
  PushPreferencesPatch,
  PushSettings,
  PushSubscriptionIn,
  PushSubscriptionView,
  UnsubscribeIn,
} from "../domain/contract";

export const notificationsApi = {
  settings: (): Promise<PushSettings> => dataOf(apiClient.GET("/v1/notifications/settings")),
  patchPreferences: (body: PushPreferencesPatch): Promise<PushPreferences> =>
    dataOf(apiClient.PATCH("/v1/notifications/settings", { body })),
  registerSubscription: (body: PushSubscriptionIn): Promise<PushSubscriptionView> =>
    dataOf(apiClient.POST("/v1/notifications/subscriptions", { body })),
  removeSubscription: async (subscriptionId: string): Promise<void> => {
    await dataOf(
      apiClient.DELETE("/v1/notifications/subscriptions/{subscription_id}", {
        params: { path: { subscription_id: subscriptionId } },
      }),
    );
  },
  unregisterEndpoint: async (body: UnsubscribeIn): Promise<void> => {
    await dataOf(apiClient.POST("/v1/notifications/unsubscribe", { body }));
  },
  sendTest: (): Promise<{ queued: number }> => dataOf(apiClient.POST("/v1/notifications/test")),
};
