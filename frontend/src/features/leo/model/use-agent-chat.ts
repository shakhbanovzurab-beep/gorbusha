import * as React from "react";

import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { useUiLanguage } from "@/hooks/use-ui-language";
import { useRouter } from "@/lib/navigation";

import type { TurnBody } from "../api/agent-api";
import { lastQuestion } from "../domain/agent-history";
import { contextKey, type LeoContext } from "../domain/context";
import { withEpilogues } from "../domain/epilogues";
import { isRecorded, type LiveTurn, mergedConversation, type TurnKind } from "../domain/live-turns";
import { pageSubject } from "../domain/page-subject";
import type { LeoMessage } from "../domain/types";
import { voiceScopeOf } from "../domain/voice-wire";
import { channelOf, shownIn } from "./agent-channel";
import { chooseThread, messagesKey, scopeOf, threadsKey, useAgentThread } from "./agent-thread";
import { refusal, runTurn, stopTurn } from "./agent-turn-runner";
import { addTurn, dropTurns, failedReply, liveTurns, subscribeTurns, updateTurn, withMeasured } from "./agent-turns";
import { uploadedAttachments } from "./agent-uploads";
import { answerClarification as answerClarificationAction } from "./clarification-actions";
import { liveEpilogues, subscribeEpilogues } from "./epilogues";
import type { LeoChat } from "./leo-chat";
import { useAgentThreads } from "./use-agent-threads";
import { useSettledEpilogues } from "./use-settled-epilogues";

/** Leo на настоящем API: разговор пространства человека или платформы, его ходы, «Стоп», «Ещё раз» и правка. */
export function useAgentChat({ page, context }: { page: string; context: LeoContext }): LeoChat {
  const scopeKey = contextKey(context);
  const scope = scopeOf(context);
  const channel = channelOf(context);
  const locale = useUiLanguage();
  const router = useRouter();
  const queryClient = useQueryClient();
  const t = useTranslations("leo");
  const turns = React.useSyncExternalStore(
    subscribeTurns,
    () => liveTurns(scopeKey),
    () => liveTurns(scopeKey),
  );
  const epilogues = React.useSyncExternalStore(subscribeEpilogues, liveEpilogues, liveEpilogues);
  const [thinkLonger, setThinkLonger] = React.useState(false);
  const asking = turns.some((turn) => turn.reply.status === "streaming");
  const thread = useAgentThread(channel.routes, scopeKey, scope, !asking);
  const threads = useAgentThreads(channel.routes, scopeKey, scope, thread.threadId);
  const visible = turns.filter((turn) => turn.threadId === thread.threadId || turn.threadId === null);
  // Эпилог после одобрения идёт в своём треде: пока он пишет, новый вопрос ждёт, а «Стоп» останавливает его.
  const shown = epilogues.filter((epilogue) => epilogue.threadId !== null && epilogue.threadId === thread.threadId);
  const writing = shown.find((epilogue) => epilogue.reply?.status === "streaming");
  const isBusy = asking || writing !== undefined;
  const merged = withMeasured(mergedConversation(thread.conversation, visible), visible);
  const messages = shownIn(channel, withEpilogues(merged, shown));
  useSettledEpilogues(epilogues);

  // Записанный историей ход больше не нужен: его ответ уже в ней.
  React.useEffect(() => {
    dropTurns(scopeKey, (turn) => isRecorded(turn, thread.conversation));
  }, [scopeKey, thread.conversation]);

  const ask = async (
    kind: TurnKind,
    question: LeoMessage,
    body: TurnBody,
    files: readonly File[] = [],
  ): Promise<LeoMessage | undefined> => {
    const key = crypto.randomUUID();
    const startedAt = Date.now();
    const reply: LeoMessage = {
      id: `${key}:reply`,
      role: "assistant",
      content: "",
      status: "streaming",
      steps: [],
      startedAt,
    };
    const turn: LiveTurn = { key, kind, threadId: thread.threadId, question, reply, runId: null, seq: 0, startedAt };
    addTurn(scopeKey, turn);
    let threadId = thread.threadId;
    if (threadId === null) {
      try {
        threadId = (await channel.routes.createThread(scope, `${key}:thread`)).id;
      } catch (error) {
        updateTurn(scopeKey, key, (live) => ({ ...live, reply: failedReply(live.reply, ...refusal(error)) }));
        return turnOfKey(key)?.reply;
      }
      const created = threadId;
      updateTurn(scopeKey, key, (live) => ({ ...live, threadId: created }));
      chooseThread(scopeKey, created);
    }
    if (files.length > 0) {
      try {
        body.upload_ids = await uploadedAttachments(files);
      } catch (error) {
        console.warn("Leo: файлы вопроса не загрузились", error);
        updateTurn(scopeKey, key, (live) => ({ ...live, reply: failedReply(live.reply, "upload_failed") }));
        return turnOfKey(key)?.reply;
      }
    }
    const settledThread = threadId;
    return runTurn({
      routes: channel.routes,
      scope: scopeKey,
      key,
      threadId,
      body,
      onNavigate: (path) => router.push(path),
      onSettled: () => {
        void queryClient.invalidateQueries({ queryKey: messagesKey(settledThread) });
        void queryClient.invalidateQueries({ queryKey: threadsKey(scopeKey) });
      },
    });
  };

  const turnOfKey = (key: string) => liveTurns(scopeKey).find((turn) => turn.key === key);
  // Строка запроса читается в момент вопроса: фильтры страницы в адресе не перерисовывают Leo.
  const base = () => {
    const surface = { path: page, subject: pageSubject(page, window.location.search) };
    return { locale, surface, supersede: false, think_longer: thinkLonger };
  };

  const send = (content: string, files: File[] = []): Promise<LeoMessage | undefined> => {
    if (isBusy) return Promise.resolve(undefined);
    const attachments = files.map((file) => ({
      id: crypto.randomUUID(),
      name: file.name,
      size: file.size,
      type: file.type,
    }));
    const question: LeoMessage = {
      id: crypto.randomUUID(),
      role: "user",
      content,
      status: "done",
      attachments: attachments.length > 0 ? attachments : undefined,
    };
    return ask("new", question, { ...base(), text: content }, files);
  };

  const again = (kind: Exclude<TurnKind, "new">, content?: string) => {
    const last = lastQuestion(messages);
    if (isBusy || last === undefined) return;
    const text = content ?? last.content;
    const question: LeoMessage = { ...last, content: text };
    const replaces = kind === "edit" ? { edit_of: last.id } : { regenerate_of: last.id };
    void ask(kind, question, { ...base(), text, ...replaces });
  };

  const stop = () => {
    const running = turns.find((turn) => turn.reply.status === "streaming");
    let stopping: Promise<void> | undefined;
    if (running) stopping = stopTurn(channel.routes, scopeKey, running.key);
    else if (writing) stopping = channel.routes.cancel(writing.runId);
    stopping?.catch(() => toast.error(t("failure.stopFailed")));
  };

  const reset = () => {
    dropTurns(scopeKey, (turn) => turn.reply.status !== "streaming");
    chooseThread(scopeKey, null);
  };

  // Карточку из пунктов дайджеста сервер кладёт в тот же ответ (AG-R2): история перечитывается и показывает её.
  const addProposal = () => void queryClient.invalidateQueries({ queryKey: messagesKey(thread.threadId) });

  // Голос — у разговора человека в его пространстве или workspace; реплики разговора сервер пишет в тред.
  const voiceScope = channel.owner === "person" ? voiceScopeOf(context) : null;
  const voice = voiceScope
    ? {
        target: { scope: voiceScope, threadId: thread.threadId, path: page, locale },
        refresh: (threadId: string | null) => {
          if (threadId !== null && threadId !== thread.threadId) chooseThread(scopeKey, threadId);
          void queryClient.invalidateQueries({ queryKey: messagesKey(threadId ?? thread.threadId) });
          void queryClient.invalidateQueries({ queryKey: threadsKey(scopeKey) });
        },
      }
    : undefined;

  return {
    messages,
    isBusy,
    loading: thread.loading,
    send,
    stop,
    regenerate: () => again("regenerate"),
    editLast: (content: string) => again("edit", content),
    addProposal,
    answerClarification: (clarification, answer) =>
      answerClarificationAction(channel.routes, queryClient, clarification, answer),
    reset,
    earlier: thread.earlier,
    attachments: channel.attachments,
    owner: channel.owner,
    memoryThreadId: channel.owner === "person" ? thread.threadId : null,
    threads,
    voice,
    thinkLonger: { on: thinkLonger, toggle: () => setThinkLonger((on) => !on) },
  };
}
