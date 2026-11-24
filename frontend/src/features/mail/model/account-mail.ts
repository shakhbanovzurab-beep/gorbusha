"use client";

import { useEffect } from "react";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { mailApi } from "../api/account-mail-api";
import type { MailDetail, MailMessage, SendMail } from "../domain/api-contract";
import type { Attachment, AttachmentKind, Mail, MailFolder } from "../domain/mail";
import { replaceMails, useMailItems } from "./mail-store";
import { useMail } from "./use-mail";

const panel = () => (window.location.pathname.startsWith("/store") ? "store" : "supplier");

export const mailFoldersKey = () => ["mail", "folders", panel()] as const;

function attachmentKind(contentType: string): AttachmentKind {
  if (contentType.startsWith("image/")) return "image";
  if (contentType.startsWith("application/pdf")) return "document";
  return "document";
}

function mailOf(message: MailMessage, folder: MailFolder): Mail {
  return {
    id: message.id,
    accountId: 1,
    from: { name: message.from_name, email: message.from_address },
    to: message.to.map((item) => ({ name: item.name, email: item.address })),
    cc: message.cc.map((item) => ({ name: item.name, email: item.address })),
    subject: message.subject,
    body: message.snippet,
    receivedAt: message.sent_at,
    folder,
    isRead: message.seen,
    isPinned: false,
    isPriority: false,
    labels: [],
    attachments: [],
    messageCount: 1,
  };
}

function withDetail(mail: Mail, detail: MailDetail): Mail {
  const attachments: Attachment[] = detail.attachments.map((item) => ({
    id: item.id,
    name: item.filename,
    size: item.size_bytes,
    kind: attachmentKind(item.content_type),
  }));
  const body = [detail.body_text, detail.body_html, detail.snippet].find(
    (value) => value !== null && value.trim() !== "",
  );
  return {
    ...mail,
    body: body ?? "",
    attachments,
    isRead: true,
  };
}

export function useMailboxAccount() {
  return useQuery({
    queryKey: ["mail", "account", panel()],
    queryFn: mailApi.mailbox,
    retry: false,
  });
}

export function useMailFolders() {
  return useQuery({ queryKey: mailFoldersKey(), queryFn: mailApi.folders });
}

/** Hydrates the store from the folder the sidebar chose; Priority reads the inbox and filters. */
export function useAccountMail() {
  const client = useQueryClient();
  const mails = useMailItems();
  const [{ folder }] = useMail();
  const mailbox = useMailboxAccount();
  const folders = useMailFolders();
  const role = folder === "priority" ? "inbox" : folder;
  const target = folders.data?.find((item) => item.role === role);
  const messages = useQuery({
    queryKey: ["mail", "messages", target?.id, panel(), role],
    queryFn: () => mailApi.messages(target?.id ?? null, ""),
    enabled: target !== undefined,
  });
  useEffect(() => {
    if (messages.data) replaceMails(messages.data.map((message) => mailOf(message, role)));
  }, [messages.data, role]);
  useEffect(() => {
    if (folders.data && target === undefined) replaceMails([]);
  }, [folders.data, target]);
  useEffect(() => {
    if (mailbox.isError || mailbox.data?.status === "failed") {
      void mailApi.ensureMailbox().then(() => {
        void client.invalidateQueries({ queryKey: ["mail"] });
      });
      return;
    }
    if (mailbox.data?.status === "ready") {
      void mailApi.sync().then(() => {
        void client.invalidateQueries({ queryKey: ["mail"] });
      });
    }
  }, [client, mailbox.data?.status, mailbox.isError]);
  return { mails, folders, messages };
}

export function useSendMail() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: SendMail) => mailApi.send(body),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["mail"] });
    },
  });
}

/** Pulls new mail from IMAP and lets every mail query render it. */
export function useSyncMailbox() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: mailApi.sync,
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["mail"] });
    },
  });
}

export function useMailDetail(id: string | null) {
  return useQuery({
    queryKey: ["mail", "detail", id],
    queryFn: () => mailApi.message(id as string),
    enabled: id !== null,
  });
}

export function mailWithDetail(mail: Mail, detail: MailDetail): Mail {
  return withDetail(mail, detail);
}

export { mailApi };
