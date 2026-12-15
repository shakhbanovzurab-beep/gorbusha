"use client";

import { File, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Empty, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";

import { deleteDraft, openSavedDraft } from "../../model/mail-commands";
import { useDrafts } from "../../model/queries";
import { useMailDates } from "../use-mail-dates";

/** Черновики: продолжить с того места, где остановились, или удалить. */
export function DraftsList() {
  const t = useTranslations("mail.drafts");
  const drafts = useDrafts();
  const { listDate } = useMailDates();

  const open = (id: string) => {
    openSavedDraft(id).catch(() => toast.error(t("openFailed")));
  };
  const remove = (id: string) => {
    deleteDraft(id).then(
      () => void drafts.refetch(),
      () => toast.error(t("deleteFailed")),
    );
  };

  if (drafts.isPending) return <Skeleton className="m-3 h-16" />;
  if (!drafts.data?.length)
    return (
      <Empty className="h-full">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <File />
          </EmptyMedia>
          <EmptyTitle>{t("empty")}</EmptyTitle>
        </EmptyHeader>
      </Empty>
    );

  return (
    <ul className="h-full overflow-y-auto">
      {drafts.data.map((draft) => (
        <li key={draft.id} className="group flex items-center gap-2 border-b px-3 py-2.5 hover:bg-muted/60">
          <button type="button" className="flex min-w-0 flex-1 flex-col text-start" onClick={() => open(draft.id)}>
            <span className="flex items-center gap-2">
              <span className="font-medium text-destructive text-xs">{t("draft")}</span>
              <span dir="auto" className="truncate text-sm">
                {draft.to.join(", ") || t("noRecipients")}
              </span>
              <span className="ms-auto shrink-0 text-muted-foreground text-xs">{listDate(draft.updated_at).text}</span>
            </span>
            <span dir="auto" className="truncate text-muted-foreground text-sm">
              {draft.subject || t("noSubject")}
            </span>
          </button>
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={() => remove(draft.id)}
            aria-label={t("delete")}
            title={t("delete")}
          >
            <Trash2 />
          </Button>
        </li>
      ))}
    </ul>
  );
}
