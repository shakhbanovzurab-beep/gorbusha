import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { apiErrorDescription } from "@/lib/api/error-description";

import { apiAccessApi } from "../api/api-access-api";
import type { ApiAccount, ApiKeyDraft, ApiLogsFilter, TelegramDraft, WebhookDraft } from "../domain/contract";

const root = (account: ApiAccount) => ["api-access", account] as const;
const keysKey = (account: ApiAccount) => [...root(account), "keys"] as const;
const logsKey = (account: ApiAccount, filter: ApiLogsFilter) => [...root(account), "logs", filter] as const;
const webhooksKey = (account: ApiAccount) => [...root(account), "webhooks"] as const;
const deliveriesKey = (account: ApiAccount, id: string) => [...root(account), "deliveries", id] as const;
const telegramKey = (account: ApiAccount) => [...root(account), "telegram"] as const;

export function useApiOverview(account: ApiAccount) {
  return useQuery({
    queryKey: [...root(account), "overview"],
    queryFn: () => apiAccessApi.overview(account),
  });
}

export function useApiKeys(account: ApiAccount) {
  return useQuery({ queryKey: keysKey(account), queryFn: () => apiAccessApi.listKeys(account) });
}

export function useApiLogs(account: ApiAccount, filter: ApiLogsFilter) {
  return useQuery({
    queryKey: logsKey(account, filter),
    queryFn: () => apiAccessApi.logs(account, filter),
    placeholderData: (previous) => previous,
  });
}

export function useWebhooks(account: ApiAccount) {
  return useQuery({ queryKey: webhooksKey(account), queryFn: () => apiAccessApi.listWebhooks(account) });
}

export function useDeliveries(account: ApiAccount, endpointId: string | null) {
  return useQuery({
    queryKey: deliveriesKey(account, endpointId ?? ""),
    queryFn: () => apiAccessApi.deliveries(account, endpointId ?? ""),
    enabled: endpointId !== null,
  });
}

export function useTelegram(account: ApiAccount) {
  return useQuery({ queryKey: telegramKey(account), queryFn: () => apiAccessApi.telegram(account) });
}

interface ToastError {
  onError: (error: unknown) => void;
}

/** Все изменения ключей, вебхуков и Telegram: после успеха обновляется и список, и сводка. */
export function useApiAccessActions(account: ApiAccount, onError: ToastError["onError"]) {
  const client = useQueryClient();
  const refresh = () => client.invalidateQueries({ queryKey: root(account) });
  const keys = () => client.invalidateQueries({ queryKey: keysKey(account) });
  const webhooks = () => client.invalidateQueries({ queryKey: webhooksKey(account) });
  const telegram = () => client.invalidateQueries({ queryKey: telegramKey(account) });

  const createKey = useMutation({
    mutationFn: (draft: ApiKeyDraft) => apiAccessApi.createKey(account, draft),
    onSettled: () => {
      void keys();
      void refresh();
    },
    onError,
  });
  const updateKey = useMutation({
    mutationFn: ({ id, draft }: { id: string; draft: Partial<ApiKeyDraft> }) =>
      apiAccessApi.updateKey(account, id, draft),
    onSettled: keys,
    onError,
  });
  const revokeKey = useMutation({
    mutationFn: (id: string) => apiAccessApi.revokeKey(account, id),
    onSettled: keys,
    onError,
  });
  const deleteKey = useMutation({
    mutationFn: (id: string) => apiAccessApi.deleteKey(account, id),
    onSettled: () => {
      void keys();
      void refresh();
    },
    onError,
  });

  const createWebhook = useMutation({
    mutationFn: (draft: WebhookDraft) => apiAccessApi.createWebhook(account, draft),
    onSettled: () => {
      void webhooks();
      void refresh();
    },
    onError,
  });
  const toggleWebhook = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) =>
      apiAccessApi.updateWebhook(account, id, { enabled }),
    onSettled: webhooks,
    onError,
  });
  const deleteWebhook = useMutation({
    mutationFn: (id: string) => apiAccessApi.deleteWebhook(account, id),
    onSettled: () => {
      void webhooks();
      void refresh();
    },
    onError,
  });
  const testWebhook = useMutation({
    mutationFn: (id: string) => apiAccessApi.testWebhook(account, id),
    onSettled: (delivery) => {
      if (delivery) void client.invalidateQueries({ queryKey: deliveriesKey(account, delivery.endpointId) });
    },
    onError,
  });

  const connectTelegram = useMutation({
    mutationFn: (draft: TelegramDraft) => apiAccessApi.connectTelegram(account, draft),
    onSettled: () => {
      void telegram();
      void refresh();
    },
    onError,
  });
  const pauseTelegram = useMutation({
    mutationFn: (paused: boolean) => apiAccessApi.pauseTelegram(account, paused),
    onSettled: telegram,
    onError,
  });
  const disconnectTelegram = useMutation({
    mutationFn: () => apiAccessApi.disconnectTelegram(account),
    onSettled: () => {
      void telegram();
      void refresh();
    },
    onError,
  });

  return {
    createKey,
    updateKey,
    revokeKey,
    deleteKey,
    createWebhook,
    toggleWebhook,
    deleteWebhook,
    testWebhook,
    connectTelegram,
    pauseTelegram,
    disconnectTelegram,
  };
}

/** Пробный запрос из документации; после ответа обновляются журнал и сводка. */
export function usePlayground(account: ApiAccount) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ keyId, path }: { keyId: string; path: string }) => apiAccessApi.playground(account, keyId, path),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: [...root(account), "logs"] });
      void client.invalidateQueries({ queryKey: [...root(account), "overview"] });
    },
  });
}

/** Ошибки действий показываем одинаково; текст приходит из API или общий. */
export const showActionError = (error: unknown) => {
  toast.error(apiErrorDescription(error));
};
