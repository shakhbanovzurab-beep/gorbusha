"use client";

import { ChevronLeft } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { useMe } from "@/features/identity/model/session-store";
import { Link, useParams, usePathname } from "@/lib/navigation";

import { useWhiteboardSession, useWhiteboards } from "../model/use-whiteboard";
import { WhiteboardCanvas } from "./whiteboard-canvas";

const baseOf = (path: string) => (path.startsWith("/store") ? "/store" : "/app");

export function WhiteboardEditor() {
  const me = useMe();
  const path = usePathname();
  const role = path.startsWith("/store") ? "store" : "supplier";
  const accountId = me?.accounts?.find((item) => item.kind === role)?.account_id ?? null;
  if (!me) return <Spinner className="mx-auto my-16" />;
  return <EditorBody accountId={accountId} path={path} />;
}

function EditorBody({ accountId, path }: { accountId: string | null; path: string }) {
  const t = useTranslations("whiteboards");
  const { id = "" } = useParams<{ id: string }>();
  const base = baseOf(path);
  const boards = useWhiteboards();
  const title = boards.data?.find((board) => board.id === id)?.title ?? t("untitled");
  const { session, state, initial, error } = useWhiteboardSession(id, accountId);

  const save =
    state.save === "saved"
      ? t("saved")
      : state.save === "saving" || state.save === "loading"
        ? t("saving")
        : state.save === "too_large"
          ? t("tooLarge")
          : t("failed");

  return (
    // Доска занимает всю страницу: вместо полей оболочки — свои узкие, высота — весь экран под шапкой.
    <div
      data-content-padding={false}
      className="flex h-(--panel-screen) flex-col gap-2 p-2 pb-[max(--spacing(2),var(--panel-edge))] md:p-3"
    >
      <header className="flex min-w-0 items-center gap-2">
        <Button variant="ghost" size="icon-sm" asChild aria-label={t("back")}>
          <Link href={`${base}/whiteboards`}>
            <ChevronLeft />
          </Link>
        </Button>
        <h1 className="min-w-0 flex-1 truncate font-semibold text-lg">{title}</h1>
        <span className="text-muted-foreground text-xs">
          {state.people.length > 0 ? [...new Set(state.people.map((person) => person.name))].join(", ") : null}
        </span>
      </header>
      <div className="min-h-0 flex-1 overflow-hidden rounded-xl border">
        {error ? (
          <p className="p-6 text-muted-foreground text-sm">{t("emptyText")}</p>
        ) : initial ? (
          <WhiteboardCanvas
            initial={initial}
            session={session}
            title={title}
            readOnly={false}
            save={save}
            state={state}
          />
        ) : (
          <Spinner className="mx-auto my-16" />
        )}
      </div>
    </div>
  );
}
