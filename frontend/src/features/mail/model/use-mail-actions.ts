import { type InfiniteData, type QueryClient, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { mailApi } from "../api/mail-api";
import type { MailFolder, MailMessage, MailPage } from "../domain/types";
import { mailRoute } from "./mail-route";
import { mailKeys, useFolders } from "./queries";

type Pages = InfiniteData<MailPage, string | null>;

/** Меняет письма во всех открытых списках сразу и возвращает, как было, — для отката. */
function patchLists(client: QueryClient, change: (item: MailMessage) => MailMessage | null) {
  const before = client.getQueriesData<Pages>({ queryKey: mailKeys.lists() });
  client.setQueriesData<Pages>({ queryKey: mailKeys.lists() }, (data) =>
    data
      ? {
          ...data,
          pages: data.pages.map((page) => ({
            ...page,
            items: page.items.flatMap((item) => {
              const next = change(item);
              return next ? [next] : [];
            }),
          })),
        }
      : data,
  );
  return () => {
    for (const [key, value] of before) client.setQueryData(key, value);
  };
}

const roleFolder = (folders: MailFolder[] | undefined, role: string) => folders?.find((item) => item.role === role);

/** Действия с письмами: сразу видны в списке, подтверждаются сервером, откатываются при отказе. */
export function useMailActions() {
  const client = useQueryClient();
  const t = useTranslations("mail.toasts");
  const common = useTranslations("common");
  const folders = useFolders();
  const settle = () => {
    for (const queryKey of [
      mailKeys.lists(),
      mailKeys.folders(),
      mailKeys.counts(),
      mailKeys.labels(),
      mailKeys.waiting(),
    ])
      void client.invalidateQueries({ queryKey });
    void client.invalidateQueries({ queryKey: [...mailKeys.all(), "thread"] });
  };
  const run = (undo: () => void, call: Promise<unknown>) =>
    call
      .catch(() => {
        undo();
        toast.error(t("actionFailed"));
      })
      .finally(settle);

  const flags = (ids: string[], change: { seen?: boolean; starred?: boolean }) => {
    const set = new Set(ids);
    const undo = patchLists(client, (item) => (set.has(item.id) ? { ...item, ...change } : item));
    return run(undo, mailApi.flags(ids, change));
  };

  const move = async (ids: string[], folder: MailFolder | undefined) => {
    if (!folder || ids.length === 0) return;
    const set = new Set(ids);
    const undo = patchLists(client, (item) => (set.has(item.id) ? null : item));
    mailRoute.clearSelection();
    if (ids.includes(mailRoute.current().openId ?? "")) mailRoute.open(null);
    await run(undo, mailApi.move(ids, folder.id));
    toast(t("moved", { count: ids.length, folder: folder.name }));
  };

  const remove = async (ids: string[]) => {
    const set = new Set(ids);
    const undo = patchLists(client, (item) => (set.has(item.id) ? null : item));
    mailRoute.clearSelection();
    if (ids.includes(mailRoute.current().openId ?? "")) mailRoute.open(null);
    await run(undo, mailApi.remove(ids));
    const trash = roleFolder(folders.data, "trash");
    toast(t("deleted", { count: ids.length }), {
      action: trash ? { label: common("actions.undo"), onClick: () => void restore(ids) } : undefined,
    });
  };

  const restore = async (ids: string[]) => {
    const inbox = roleFolder(folders.data, "inbox");
    if (inbox) await run(() => undefined, mailApi.move(ids, inbox.id));
  };

  return {
    folders,
    read: (ids: string[], seen: boolean) => flags(ids, { seen }),
    star: (ids: string[], starred: boolean) => flags(ids, { starred }),
    move,
    archive: (ids: string[]) => move(ids, roleFolder(folders.data, "archive")),
    spam: (ids: string[]) => move(ids, roleFolder(folders.data, "spam")),
    inbox: (ids: string[]) => move(ids, roleFolder(folders.data, "inbox")),
    remove,
    label: (labelId: string, ids: string[], on: boolean) => {
      const set = new Set(ids);
      const undo = patchLists(client, (item) =>
        set.has(item.id)
          ? {
              ...item,
              labels: on ? [...new Set([...item.labels, labelId])] : item.labels.filter((id) => id !== labelId),
            }
          : item,
      );
      return run(undo, mailApi.label(labelId, ids, on));
    },
    readAll: (folderId: string) => run(() => undefined, mailApi.readFolder(folderId)),
    download: async (attachmentId: string) => {
      try {
        const link = await mailApi.attachment(attachmentId);
        const anchor = document.createElement("a");
        anchor.href = link.url;
        anchor.download = link.filename;
        anchor.rel = "noopener";
        anchor.click();
      } catch {
        toast.error(t("actionFailed"));
      }
    },
  };
}
