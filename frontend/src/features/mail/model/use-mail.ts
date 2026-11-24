"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { filesApi } from "@/features/file-manager/api/files-api";

import { mailApi } from "../api/mail-api";
import type { Flags, SendMail } from "../domain/contract";

const keys = {
  folders: ["mail", "folders"] as const,
  messages: (folder: string | null, query: string) => ["mail", "messages", folder, query] as const,
  message: (id: string | null) => ["mail", "message", id] as const,
};

export function useMailbox() {
  return useQuery({ queryKey: ["mail", "mailbox"], queryFn: mailApi.mailbox, retry: false });
}

export function useMailFolders() {
  return useQuery({ queryKey: keys.folders, queryFn: mailApi.folders });
}

export function useMailMessages(folder: string | null, query: string) {
  return useQuery({
    queryKey: keys.messages(folder, query),
    queryFn: () => mailApi.messages(folder, query),
    enabled: folder !== null,
  });
}

export function useMailMessage(id: string | null) {
  return useQuery({
    queryKey: keys.message(id),
    queryFn: () => mailApi.message(id as string),
    enabled: id !== null,
  });
}

export function useSyncMail() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: mailApi.sync,
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["mail"] });
    },
  });
}

export function useMailInsights(folder: string | null) {
  return useQuery({
    queryKey: ["mail", "insights", folder],
    queryFn: () => mailApi.insights(folder),
    enabled: folder !== null,
  });
}

export function useMailInsight(id: string | null) {
  return useQuery({
    queryKey: ["mail", "insight", id],
    queryFn: () => mailApi.insight(id as string),
    enabled: id !== null,
  });
}

export function useMoveMail() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, folderId }: { id: string; folderId: string }) => mailApi.move(id, folderId),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["mail"] });
    },
  });
}

export function useMailFlags() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, flags }: { id: string; flags: Flags }) => mailApi.flags(id, flags),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["mail", "messages"] });
      void client.invalidateQueries({ queryKey: ["mail", "folders"] });
    },
  });
}

export function useSendMail() {
  const client = useQueryClient();
  const t = useTranslations("mail");
  return useMutation({
    mutationFn: (body: SendMail) => mailApi.send(body),
    onSuccess: () => {
      toast.success(t("compose.sent"));
      void client.invalidateQueries({ queryKey: ["mail"] });
    },
    onError: () => toast.error(t("compose.failed")),
  });
}

export async function downloadAttachment(id: string) {
  const link = await mailApi.attachment(id);
  window.open(link.url, "_blank", "noopener,noreferrer");
}

export function useAttachableFiles() {
  return useQuery({ queryKey: ["mail", "files"], queryFn: filesApi.list });
}
