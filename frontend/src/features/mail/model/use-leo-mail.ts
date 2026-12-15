import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { tasksApi } from "@/features/kanban/api/tasks-api";

import { leoMailApi } from "../api/leo-mail-api";
import { draftFor, paragraphs } from "../domain/compose";
import type { AttentionAction, MailDetail, ReplyMode, Task } from "../domain/types";
import { mailKeys, useMailbox } from "./queries";
import { openDraft } from "./use-draft-sync";

/** Работа с письмом через Leo: ответ в черновик, «Ждут вас», задачи из письма. Leo ничего не отправляет сам. */
export function useLeoMail() {
  const client = useQueryClient();
  const t = useTranslations("mailAssist.leo");
  const mailbox = useMailbox();
  const refresh = (id: string) => {
    for (const queryKey of [mailKeys.reading(id), mailKeys.waiting(), mailKeys.counts(), mailKeys.lists()])
      void client.invalidateQueries({ queryKey });
  };

  const reply = useMutation({
    mutationFn: async ({
      message,
      mode,
      header,
    }: {
      message: MailDetail;
      mode: ReplyMode;
      header: (m: MailDetail) => string;
    }) => {
      const { text } = await leoMailApi.reply(message.id, mode);
      const base = draftFor("reply", message, mailbox.data?.address ?? "", header);
      return openDraft({ ...base, html: paragraphs(text) + base.html });
    },
    onSuccess: () => {
      toast.success(t("draftReady"));
      void client.invalidateQueries({ queryKey: mailKeys.drafts() });
    },
  });

  const attention = useMutation({
    mutationFn: ({ id, action, until }: { id: string; action: AttentionAction; until?: string }) =>
      leoMailApi.attention(id, action, until),
    onSuccess: (_, { id, action }) => {
      refresh(id);
      if (action === "dismiss") toast(t("dismissed"));
    },
    onError: () => toast.error(t("failed")),
  });

  const readNow = useMutation({
    mutationFn: (id: string) => leoMailApi.readNow(id),
    onSuccess: (_, id) => refresh(id),
    onError: () => toast.error(t("failed")),
  });

  /** Задача в «Задачах»: доска живёт на своих ресурсах, кэш почты она не трогает. */
  const createTask = ({ task, message }: { task: Task; message: MailDetail }) =>
    tasksApi
      .create(
        {
          title: task.text.slice(0, 200),
          description: t("taskFrom", { subject: message.subject, sender: message.from_address }),
          status: "todo",
          due_on: /^\d{4}-\d{2}-\d{2}/.test(task.due) ? task.due.slice(0, 10) : null,
        },
        `mail:${message.id}:${task.text.slice(0, 80)}`,
      )
      .then(
        () => toast.success(t("taskCreated")),
        () => toast.error(t("failed")),
      );

  return { reply, attention, readNow, createTask };
}
