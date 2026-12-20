"use client";

import { type ReactNode, useState } from "react";

import { Share2 } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Skeleton } from "@/components/ui/skeleton";

import { DEFAULT_SHARE_SETTINGS } from "../domain/share-link";
import { copyShareLink, retryShareLink, stopSharing, updateShareLink, useShareLink } from "../model/share-link";
import { ShareLinkSettingsView } from "./share-link-settings";

/** The popover only opens in the browser, so the page's origin is there to build the full address. */
const absoluteUrl = (path: string) =>
  typeof window === "undefined" ? path : new URL(path, window.location.origin).href;

async function whileBusy(action: () => Promise<void>, done: () => void) {
  try {
    await action();
  } finally {
    done();
  }
}

/** Share by link: people outside the meeting open the notes, with what the link shows set here. */
export function ShareLinkPanel({ noteId }: { readonly noteId: string }) {
  const t = useTranslations("notesShare");
  const notes = useTranslations("notes");
  const common = useTranslations("common");
  const words = { share: t, notes };
  const state = useShareLink(noteId);
  const [pending, setPending] = useState(false);
  const [turningOn, setTurningOn] = useState(false);

  const run = (action: () => Promise<void>) => {
    setPending(true);
    void whileBusy(action, () => {
      setPending(false);
      setTurningOn(false);
    });
  };
  const link = state.status === "ready" ? state.data.link : null;
  const url = link ? absoluteUrl(link.path) : "";
  const toggle = (on: boolean) => {
    setTurningOn(on);
    run(() => (on ? updateShareLink(noteId, DEFAULT_SHARE_SETTINGS, words) : stopSharing(noteId, words)));
  };
  const change = (patch: Partial<typeof DEFAULT_SHARE_SETTINGS>) => {
    if (!link || pending) return;
    run(() => updateShareLink(noteId, { ...link.settings, ...patch }, words));
  };

  let body: ReactNode;
  if (state.status === "loading") {
    body = (
      <div className="flex flex-col gap-3 p-4">
        <Skeleton className="h-4 w-32" />
        <Skeleton className="h-8 w-full" />
      </div>
    );
  } else if (state.status === "error") {
    body = (
      <div className="flex items-center justify-between gap-2 p-4 text-sm">
        <span className="text-muted-foreground">{t("panel.loadFailed")}</span>
        <Button variant="outline" size="xs" onClick={() => void retryShareLink(noteId)}>
          {common("actions.retry")}
        </Button>
      </div>
    );
  } else {
    body = (
      <ShareLinkSettingsView
        url={url}
        link={link}
        checked={link !== null || turningOn}
        busy={pending}
        onToggle={toggle}
        onChange={change}
        onCopy={() => void copyShareLink(url, common)}
      />
    );
  }

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="outline" size="sm">
          <Share2 data-icon="inline-start" />
          {t("button")}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 max-w-[calc(100vw-2rem)] gap-0 p-0">
        {body}
      </PopoverContent>
    </Popover>
  );
}
