"use client";

import { RotateCcw } from "lucide-react";
import { useTranslations } from "use-intl";

import type { ClarificationAnswer, LeoClarification } from "../domain/clarification";
import { withoutCites } from "../domain/markdown-cites";
import type { LeoProposal } from "../domain/proposals";
import type { LeoSource } from "../domain/sources";
import type { LeoMessage } from "../domain/types";
import { CitedAnswer } from "./cited/cited-answer";
import { LeoArtifacts } from "./leo-artifacts";
import { LeoClarificationCard } from "./leo-clarification-card";
import { CopyAction, MessageAction } from "./leo-message-actions";
import { LeoReplyError } from "./leo-reply-error";
import { LeoSteps } from "./leo-steps";
import { LeoMarkdown } from "./markdown/leo-markdown";
import { LeoProposalCard } from "./proposal/leo-proposal";

interface AssistantMessageProps {
  readonly message: LeoMessage;
  readonly isLast: boolean;
  readonly canRegenerate: boolean;
  readonly onRegenerate: () => void;
  readonly onClarificationAnswer?: (clarification: LeoClarification, answer: ClarificationAnswer) => Promise<void>;
}

interface AssistantMessageWithProposalProps extends AssistantMessageProps {
  readonly onProposal: (proposal: LeoProposal) => void;
}

export function AssistantMessage({
  message,
  isLast,
  canRegenerate,
  onRegenerate,
  onClarificationAnswer,
  onProposal,
}: AssistantMessageWithProposalProps) {
  const isStreaming = message.status === "streaming";
  return (
    <div className="flex flex-col gap-3">
      <LeoSteps message={message} />
      {message.status === "error" ? <LeoReplyError failure={message.failure} /> : null}
      <MessageBody
        message={message}
        isLast={isLast}
        isStreaming={isStreaming}
        canRegenerate={canRegenerate}
        onRegenerate={onRegenerate}
        onClarificationAnswer={onClarificationAnswer}
        onProposal={onProposal}
      />
    </div>
  );
}

interface MessageBodyProps extends AssistantMessageWithProposalProps {
  readonly isStreaming: boolean;
}

function MessageBody({
  message,
  isLast,
  isStreaming,
  canRegenerate,
  onRegenerate,
  onClarificationAnswer,
  onProposal,
}: MessageBodyProps) {
  const hasAnswer = message.content.length > 0;
  const showClarification = message.clarification !== undefined && !isStreaming;
  const showActions = !isStreaming && (hasAnswer || isLast);
  const hasExtras = showClarification || (message.artifacts?.length ?? 0) > 0 || (message.proposals?.length ?? 0) > 0;
  if (!hasAnswer && !showActions && !hasExtras) return null;
  return (
    <div className="flex flex-col gap-1">
      {hasAnswer ? <AnswerCard text={message.content} sources={message.sources} isStreaming={isStreaming} /> : null}
      <MessageExtras
        message={message}
        showClarification={showClarification}
        onClarificationAnswer={onClarificationAnswer}
        onProposal={onProposal}
      />
      {showActions ? (
        <AnswerActions message={message} isLast={isLast} canRegenerate={canRegenerate} onRegenerate={onRegenerate} />
      ) : null}
    </div>
  );
}

function MessageExtras({
  message,
  showClarification,
  onClarificationAnswer,
  onProposal,
}: {
  readonly message: LeoMessage;
  readonly showClarification: boolean;
  readonly onClarificationAnswer?: (clarification: LeoClarification, answer: ClarificationAnswer) => Promise<void>;
  readonly onProposal: (proposal: LeoProposal) => void;
}) {
  const artifacts = message.artifacts ?? [];
  const proposals = message.proposals ?? [];
  return (
    <>
      {showClarification && message.clarification ? (
        <LeoClarificationCard clarification={message.clarification} onAnswer={onClarificationAnswer} />
      ) : null}
      {artifacts.length > 0 ? <LeoArtifacts artifacts={artifacts} onProposal={onProposal} /> : null}
      {proposals.map((proposal) => (
        <LeoProposalCard key={proposal.id} proposal={proposal} />
      ))}
    </>
  );
}

function AnswerCard({ text, sources, isStreaming }: { text: string; sources?: LeoSource[]; isStreaming: boolean }) {
  const shown = sources?.length ? text : withoutCites(text);
  return (
    <div className="rounded-2xl border bg-card px-4 py-3 text-sm leading-relaxed">
      {sources?.length ? (
        <CitedAnswer text={shown} sources={sources} isStreaming={isStreaming} />
      ) : (
        <LeoMarkdown text={shown} />
      )}
      {isStreaming ? (
        <span
          className="ms-0.5 inline-block h-4 w-1.5 animate-pulse rounded-full bg-foreground align-middle"
          aria-hidden="true"
        />
      ) : null}
    </div>
  );
}

function AnswerActions({ message, isLast, canRegenerate, onRegenerate }: AssistantMessageProps) {
  const t = useTranslations("leo");
  return (
    <div className="flex flex-wrap items-center gap-0.5 ps-2">
      {/* Ответ копируется без звёздочек жирного: в письме или документе они — мусор. */}
      {message.content ? (
        <CopyAction
          text={(message.sources?.length ? message.content : withoutCites(message.content)).replaceAll("**", "")}
        />
      ) : null}
      {isLast ? (
        <MessageAction onClick={onRegenerate} disabled={!canRegenerate}>
          <RotateCcw />
          {message.status === "error" ? t("message.tryAgain") : t("message.regenerate")}
        </MessageAction>
      ) : null}
    </div>
  );
}
