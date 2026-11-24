"use client";

import { useEffect, useRef, useState } from "react";

import { Plus, RefreshCw, Search } from "lucide-react";
import { useTranslations } from "use-intl";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";

import type { MailDetail, SendMail } from "../domain/contract";
import {
  downloadAttachment,
  useMailFlags,
  useMailFolders,
  useMailInsight,
  useMailInsights,
  useMailMessage,
  useMailMessages,
  useMoveMail,
  useSendMail,
  useSyncMail,
} from "../model/use-mail";
import { ComposeDialog, type Draft, emptyDraft, replyDraft } from "./compose-dialog";
import { FolderList } from "./folder-list";
import { MailboxCard } from "./mailbox-card";
import { MessageList } from "./message-list";
import { MessageReader } from "./message-reader";
export function MailScreen() {
  const t = useTranslations("mail");
  const folders = useMailFolders();
  const sync = useSyncMail();
  const [folder, setFolder] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [chosen, setChosen] = useState<string | null>(null);
  const [composeOpen, setComposeOpen] = useState(false);
  const [draft, setDraft] = useState<Draft>(emptyDraft);
  const messages = useMailMessages(folder, query);
  const detail = useMailMessage(chosen);
  const insight = useMailInsight(chosen);
  const insights = useMailInsights(folder);
  const [focus, setFocus] = useState(true);
  const flags = useMailFlags();
  const move = useMoveMail();
  const send = useSendMail();
  const synced = useRef(false);

  useEffect(() => {
    if (synced.current) return;
    synced.current = true;
    sync.mutate(undefined, {
      onSuccess: () => {
        void folders.refetch();
      },
    });
  }, [folders, sync]);

  useEffect(() => {
    if (folder !== null || !folders.data?.length) return;
    const inbox = folders.data.find((item) => item.role === "inbox") ?? folders.data[0];
    setFolder(inbox.id);
  }, [folder, folders.data]);

  const insightMap = new Map((insights.data ?? []).map((item) => [item.message_id, item]));
  const allMessages = messages.data ?? [];
  const waiting = (insights.data ?? []).filter((item) => item.waiting || item.priority === "high");
  const shown = focus
    ? waiting
        .map((item) => allMessages.find((message) => message.id === item.message_id))
        .filter((message) => message !== undefined)
    : allMessages;

  const reply = (message: MailDetail) => {
    setDraft(replyDraft(message));
    setComposeOpen(true);
  };

  const submit = (body: SendMail) =>
    send.mutate(body, {
      onSuccess: () => {
        setComposeOpen(false);
        setDraft(emptyDraft());
      },
    });

  return (
    <div className="flex h-full min-h-0 flex-col gap-4">
      <header className="flex flex-wrap items-center gap-2">
        <h1 className="me-auto font-semibold text-2xl tracking-tight">{t("title")}</h1>
        <div className="relative">
          <Search className="pointer-events-none absolute start-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={t("inbox.filter")}
            className="w-56 ps-8"
          />
        </div>
        <Button variant="outline" size="icon-sm" onClick={() => sync.mutate()} aria-label={t("inbox.refresh")}>
          <RefreshCw className={sync.isPending ? "animate-spin" : undefined} />
        </Button>
        <Button
          onClick={() => {
            setDraft(emptyDraft());
            setComposeOpen(true);
          }}
        >
          <Plus data-icon="inline-start" />
          {t("sidebar.newEmail")}
        </Button>
      </header>

      <div className="grid min-h-0 flex-1 gap-4 md:grid-cols-[12rem_20rem_minmax(0,1fr)]">
        <aside className="flex min-h-0 flex-col gap-2 overflow-auto rounded-xl border p-2">
          <MailboxCard />
          {folders.isLoading ? (
            <Spinner className="mx-auto my-6" />
          ) : (
            <FolderList folders={folders.data ?? []} chosen={folder} onChoose={setFolder} />
          )}
        </aside>

        <section className="flex min-h-0 flex-col overflow-hidden rounded-xl border">
          <div className="flex gap-1 border-b p-2">
            <Button variant={focus ? "secondary" : "ghost"} size="sm" className="flex-1" onClick={() => setFocus(true)}>
              {t("inbox.needsYou")}
              <Badge variant="outline">{waiting.length}</Badge>
            </Button>
            <Button
              variant={focus ? "ghost" : "secondary"}
              size="sm"
              className="flex-1"
              onClick={() => setFocus(false)}
            >
              {t("inbox.allMail")}
              <Badge variant="outline">{allMessages.length}</Badge>
            </Button>
          </div>
          <div className="min-h-0 flex-1 overflow-auto">
            <MessageList
              messages={shown}
              chosen={chosen}
              onChoose={setChosen}
              loading={messages.isLoading || sync.isPending}
              insights={insightMap}
            />
          </div>
        </section>

        <section className="min-h-0 overflow-hidden rounded-xl border">
          {detail.data ? (
            <MessageReader
              message={detail.data}
              onReply={reply}
              onStar={(message) => flags.mutate({ id: message.id, flags: { starred: !message.starred } })}
              onArchive={(message) => {
                const target = folders.data?.find((item) => item.role === "archive");
                if (target) {
                  move.mutate({ id: message.id, folderId: target.id });
                  setChosen(null);
                }
              }}
              onTrash={(message) => {
                const target = folders.data?.find((item) => item.role === "trash");
                if (target) {
                  move.mutate({ id: message.id, folderId: target.id });
                  setChosen(null);
                }
              }}
              onDownload={(id) => void downloadAttachment(id)}
              insight={insight.data ?? null}
              onDraft={(text) => {
                setDraft({
                  ...emptyDraft(),
                  subject: "Re: " + (detail.data?.subject ?? ""),
                  to: detail.data?.from_address ?? "",
                  text,
                });
                setComposeOpen(true);
              }}
            />
          ) : (
            <p className="p-6 text-muted-foreground text-sm">{t("inbox.noSelection")}</p>
          )}
        </section>
      </div>

      <ComposeDialog
        open={composeOpen}
        draft={draft}
        sending={send.isPending}
        onOpenChange={setComposeOpen}
        onDraft={setDraft}
        onSend={submit}
      />
    </div>
  );
}
