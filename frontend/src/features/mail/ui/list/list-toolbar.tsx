"use client";

import { MailCheck, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";

import { threaded } from "../../domain/places";
import type { MailMessage } from "../../domain/types";
import { useSyncNow } from "../../model/mail-commands";
import { mailRoute, useMailPlace, useSelected } from "../../model/mail-route";
import { useFolders } from "../../model/queries";
import { useMailActions } from "../../model/use-mail-actions";
import { BulkActions } from "./bulk-actions";

/** Над списком: выбрать все, обновить, отметить всё прочитанным; при выборе — массовые действия. */
export function ListToolbar({ items }: { items: MailMessage[] }) {
  const t = useTranslations("mail.list");
  const selected = useSelected();
  const place = useMailPlace();
  const folders = useFolders();
  const actions = useMailActions();
  const sync = useSyncNow(() => toast.error(t("syncFailed")));
  const folder = folders.data?.find((item) =>
    place.kind === "folder" ? item.id === place.folderId : place.kind === "view" && item.role === place.view,
  );
  const allSelected = items.length > 0 && items.every((item) => selected.has(item.id));
  const someSelected = selected.size > 0;

  return (
    <div className="flex min-h-8 items-center gap-1">
      <Checkbox
        aria-label={t("selectAll")}
        checked={allSelected || (someSelected && "indeterminate")}
        onCheckedChange={() =>
          allSelected ? mailRoute.clearSelection() : mailRoute.selectAll(items.map((item) => item.id))
        }
        className="mx-2"
      />
      {someSelected ? (
        <BulkActions ids={[...selected]} items={items} />
      ) : (
        <>
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={() => sync.mutate()}
            disabled={sync.isPending}
            aria-label={t("refresh")}
            title={t("refresh")}
          >
            <RefreshCw className={sync.isPending ? "animate-spin motion-reduce:animate-none" : undefined} />
          </Button>
          {folder && folder.unread > 0 ? (
            <Button variant="ghost" size="sm" onClick={() => void actions.readAll(folder.id)}>
              <MailCheck data-icon="inline-start" />
              {t("readAll")}
            </Button>
          ) : null}
        </>
      )}
      <span className="ms-auto pe-1 text-muted-foreground text-xs tabular-nums">
        {someSelected
          ? t("selected", { count: selected.size })
          : t(threaded(place) ? "threads" : "count", { count: items.length })}
      </span>
    </div>
  );
}
