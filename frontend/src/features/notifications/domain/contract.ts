/** Contract shapes of Settings › Notifications, shared by API, model, UI and mocks. */

export type NotificationCategory = "messages" | "calls" | "orders" | "support" | "announcements";

export interface PushPreferences {
  messages: boolean;
  calls: boolean;
  orders: boolean;
  support: boolean;
  announcements: boolean;
}

export type PushPreferencesPatch = Partial<PushPreferences>;

export interface PushSubscriptionView {
  id: string;
  device_name: string;
  created_at: string;
  last_success_at: string | null;
  last_failure_at: string | null;
}

export interface PushSettings {
  push_enabled: boolean;
  vapid_public_key: string | null;
  preferences: PushPreferences;
  subscriptions: PushSubscriptionView[];
}

export interface PushSubscriptionIn {
  endpoint: string;
  keys: { p256dh: string; auth: string };
  device_name?: string | null;
}

export interface UnsubscribeIn {
  endpoint: string;
}
