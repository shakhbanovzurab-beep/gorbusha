"use client";

import { ArrowDown, History } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import {
  MessageScroller,
  MessageScrollerButton,
  MessageScrollerContent,
  MessageScrollerItem,
  MessageScrollerProvider,
  MessageScrollerViewport,
} from "@/components/ui/message-scroller";
import { Spinner } from "@/components/ui/spinner";
import { MemoryCandidateLine } from "@/features/memory/ui/memory-candidate-line";

import type { ClarificationAnswer, LeoClarification } from "../domain/clarification";
import type { LeoProposal } from "../domain/proposals";
import type { LeoMessage } from "../domain/types";
import type { LeoChat } from "../model/leo-chat";
import { AssistantMessage } from "./leo-assistant-message";
import { LeoFollowQuestion } from "./leo-follow-question";
import { LeoUserMessage } from "./leo-user-message";

interface LeoMessageListProps {
  readonly messages: LeoMessage[];
  readonly isBusy: boolean;
  /** Более ранние сообщения треда на сервере: кнопка над разговором их подгружает. */
  readonly earlier?: LeoChat["earlier"];
  /** Тред, кандидатов памяти которого строка показывает под последним ответом; null — строки нет. */
  readonly memoryThreadId: string | null;
  readonly onRegenerate: () => void;
  readonly onEditLast: (content: string) => void;
  /** Карточка одобрения, сделанная из артефакта ответа (дайджест чата), — в этот же ответ. */
  readonly onProposal: (messageId: string, proposal: LeoProposal) => void;
  /** Ответ на уточняющий вопрос Leo. */
  readonly onClarificationAnswer?: (clarification: LeoClarification, answer: ClarificationAnswer) => Promise<void>;
}

export function LeoMessageList({
  messages,
  isBusy,
  earlier,
  memoryThreadId,
  onRegenerate,
  onEditLast,
  onProposal,
  onClarificationAnswer,
}: LeoMessageListProps) {
  const t = useTranslations("leo");
  const lastAssistantId = messages.findLast((m) => m.role === "assistant")?.id;
  const lastUserId = messages.findLast((m) => m.role === "user")?.id;

  return (
    <MessageScrollerProvider autoScroll>
      <LeoFollowQuestion lastQuestionId={lastUserId} />
      {/* Высота видимой части разговора — мера для карточек: их кнопки всегда помещаются на экран (`cqh`). */}
      <MessageScroller className="min-h-0 flex-1 [container-type:size]">
        <MessageScrollerViewport>
          <MessageScrollerContent className="gap-6 px-4 py-5 group-data-[expanded=true]/leo:mx-auto group-data-[expanded=true]/leo:w-full group-data-[expanded=true]/leo:max-w-3xl">
            {earlier?.available ? (
              <Button
                variant="ghost"
                size="sm"
                className="self-center"
                disabled={earlier.loading}
                onClick={earlier.load}
              >
                {earlier.loading ? <Spinner data-icon="inline-start" /> : <History data-icon="inline-start" />}
                {t("message.earlier")}
              </Button>
            ) : null}
            {messages.map((message) => (
              <MessageScrollerItem key={message.id} messageId={message.id}>
                {message.role === "user" ? (
                  <LeoUserMessage
                    message={message}
                    canEdit={message.id === lastUserId && !isBusy}
                    onEdit={onEditLast}
                  />
                ) : (
                  <>
                    <AssistantMessage
                      message={message}
                      isLast={message.id === lastAssistantId}
                      canRegenerate={!isBusy}
                      onRegenerate={onRegenerate}
                      onProposal={(proposal) => onProposal(message.id, proposal)}
                      onClarificationAnswer={onClarificationAnswer}
                    />
                    {memoryThreadId && message.id === lastAssistantId && message.status === "done" ? (
                      <MemoryCandidateLine threadId={memoryThreadId} answerId={message.id} />
                    ) : null}
                  </>
                )}
              </MessageScrollerItem>
            ))}
          </MessageScrollerContent>
        </MessageScrollerViewport>
        <MessageScrollerButton>
          <ArrowDown />
          <span className="sr-only">{t("message.latest")}</span>
        </MessageScrollerButton>
      </MessageScroller>
    </MessageScrollerProvider>
  );
}
