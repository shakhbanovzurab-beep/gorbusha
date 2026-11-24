"use client";

import { useEffect } from "react";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { mailApi } from "../api/account-mail-api";
import type { MailDetail, MailMessage, SendMail } from "../domain/api-contract";
import type { Attachment, AttachmentKind, Mail } from "../domain/mail";
import { replaceMails, useMailItems } from "./mail-store";

const panel = () => (window.location.pathname.startsWith("/store") ? "store" : "supplier");

function attachmentKind(contentType: string): AttachmentKind {
  if (contentType.startsWith("image/")) return "image";
  if (contentType.startsWith("application/pdf")) return "document";
  return "document";
}

function mailOf(message: MailMessage): Mail {
  return {
    id: message.id,
    accountId: 1,
    from: { name: message.from_name, email: message.from_address },
    to: message.to.map((item) => ({ name: item.name, email: item.address })),
    cc: message.cc.map((item) => ({ name: item.name, email: item.address })),
    subject: message.subject,
    body: message.snippet,
    receivedAt: message.sent_at,
    folder: "inbox",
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
  };
}

export function useMailboxAccount() {
  return useQuery({
    queryKey: ["mail", "account", panel()],
    queryFn: mailApi.mailbox,
    retry: false,
  });
}

/** Hydrates the original inbox store from the real mailbox's inbox folder. */
export function useAccountMail() {
  const client = useQueryClient();
  const mails = useMailItems();
  const mailbox = useMailboxAccount();
  const folders = useQuery({
    queryKey: ["mail", "folders", panel()],
    queryFn: mailApi.folders,
  });
  const inbox = folders.data?.find((folder) => folder.role === "inbox");
  const messages = useQuery({
    queryKey: ["mail", "messages", inbox?.id, panel()],
    queryFn: () => mailApi.messages(inbox?.id ?? null, ""),
    enabled: inbox !== undefined,
  });
  useEffect(() => {
    if (messages.data) replaceMails(messages.data.map(mailOf));
  }, [messages.data]);
  useEffect(() => {
    if (mailbox.isError || mailbox.data?.status === "failed") {
      void mailApi.ensureMailbox().then(() => {
        void client.invalidateQueries({ queryKey: ["mail"] });
      });
      return;
    }
    if (mailbox.data?.status === "ready") {
      void mailApi.sync().then(() => {
        void client.invalidateQueries({ queryKey: ["mail", "folders"] });
        void client.invalidateQueries({ queryKey: ["mail", "messages"] });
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
